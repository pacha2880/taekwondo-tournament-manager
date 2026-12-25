mod input;
mod juego;
mod lecturas;

use jsonwebtoken::{Algorithm, DecodingKey, Validation, decode, errors::ErrorKind};
use serde::Deserialize;
use serde_json::{Value, json};
use worker::*;

pub enum Fault { Detail(u16, String), Format(Vec<Value>), Unauthorized(&'static str), Broken(String) }

impl From<Error> for Fault { fn from(e: Error) -> Self { Fault::Broken(e.to_string()) } }

impl Fault {
    fn answer(self) -> Result<Response> {
        let (status, detail): (u16, Value) = match self {
            Fault::Detail(status, text) => (status, text.into()),
            Fault::Format(errors) => (422, errors.into()),
            Fault::Unauthorized(text) => (401, text.into()),
            Fault::Broken(why) => { console_error!("{why}"); return Response::error("Internal Server Error", 500); }
        };
        let response = Response::from_json(&json!({"detail": detail}))?.with_status(status);
        if status == 401 { response.headers().set("WWW-Authenticate", "Bearer")?; }
        Ok(response)
    }
}

#[derive(Deserialize)]
struct Claims { sub: String, #[serde(default)] team: Value }

fn who(request: &Request, env: &Env) -> std::result::Result<(String, bool), Fault> {
    let sent = request.headers().get("Authorization")?.unwrap_or_default();
    let (scheme, token) = sent.split_once(' ').unwrap_or((&sent, ""));
    if !scheme.eq_ignore_ascii_case("bearer") { return Err(Fault::Unauthorized("No autenticado: falta el token de acceso")); }
    let mut rules = Validation::new(Algorithm::HS256);
    rules.leeway = 30;
    rules.set_required_spec_claims(&["exp", "sub"]);
    let claims = decode::<Claims>(token, &DecodingKey::from_secret(env.var("CLAVE")?.to_string().as_bytes()), &rules).map_err(|why| match why.kind() {
        ErrorKind::ExpiredSignature => Fault::Unauthorized("El token venció; inicia sesión de nuevo"),
        _ => Fault::Unauthorized("Token inválido"),
    })?.claims;
    Ok((claims.sub, claims.team != Value::Null && claims.team != Value::Bool(false)))
}

const ROLE: &str = "select json_object('active', u.is_active, 'allowed', exists(select 1 from team_user_roles r where r.user_id=u.id and r.role in ('ADMIN','CONTROL_TABLE'))) as j from team_users u where u.username=?";
#[derive(Deserialize)]
struct Role { active: u8, allowed: u8 }

fn may(role: Option<&str>) -> std::result::Result<(), Fault> {
    match role.and_then(|r| serde_json::from_str::<Role>(r).ok()) {
        Some(Role { active: 1, allowed: 1 }) => Ok(()),
        Some(Role { active: 1, .. }) => Err(Fault::Detail(403, "No tienes permiso para esta acción".into())),
        _ => Err(Fault::Unauthorized("Token inválido")),
    }
}

fn now() -> String {
    let iso = String::from(js_date(Date::now().as_millis() as f64));
    format!("{}000Z", iso.trim_end_matches('Z'))
}
fn js_date(ms: f64) -> worker::js_sys::JsString { worker::js_sys::Date::new(&ms.into()).to_iso_string() }

async fn round_of(request: &mut Request, id: &str, by: String) -> std::result::Result<juego::Round, Fault> {
    let kind = request.headers().get("Content-Type")?.unwrap_or_default();
    let body = input::parse(&request.bytes().await?, &kind).map_err(Fault::Format)?;
    let mut errors = vec![];
    let match_id = input::int4(&id.into(), &["path", "match_id"], i32::MIN as i64, &mut errors);
    let sent = input::round_score(body, &mut errors);
    if !errors.is_empty() { return Err(Fault::Format(errors)); }
    Ok(juego::Round { match_id, number: sent.round_number, red: sent.red_points, blue: sent.blue_points, by })
}

fn created(round: &juego::Round, id: i64, winner: Option<i32>) -> Result<Response> {
    Ok(Response::from_json(&json!({"round_number": round.number, "red_points": round.red, "blue_points": round.blue, "id": id, "match_id": round.match_id, "round_winner_id": winner}))?.with_status(201))
}

fn json_text(text: String) -> Result<Response> {
    let headers = Headers::new();
    headers.set("Content-Type", "application/json")?;
    Ok(Response::ok(text)?.with_headers(headers))
}

fn read_query(url: &Url) -> Option<(&'static str, Vec<i32>)> {
    let arg = |name: &str| url.query_pairs().find(|(k, _)| k == name).map(|(_, v)| v.into_owned());
    let tournament = arg("tournament_id").and_then(|v| v.parse().ok()).unwrap_or(0);
    let path: Vec<&str> = url.path().trim_matches('/').split('/').collect();
    match path[1..] {
        ["categories"] => Some((lecturas::CATEGORIAS, vec![tournament, (arg("has_registrants").as_deref() == Some("true")) as i32])),
        ["categories", id, "bracket"] => Some((lecturas::LLAVE, vec![id.parse().ok()?])),
        ["registrations"] => Some((lecturas::INSCRIPCIONES, vec![tournament])),
        ["historia"] => Some((lecturas::HISTORIA, vec![])),
        _ => None,
    }
}

// ---------------------------------------------------------------- un objeto para toda la federación

#[durable_object]
pub struct Federacion { storage: Storage, sql: SqlStorage }

impl DurableObject for Federacion {
    fn new(state: State, _env: Env) -> Self { let storage = state.storage(); Self { sql: storage.sql(), storage } }

    async fn fetch(&self, mut request: Request) -> Result<Response> {
        let url = request.url()?;
        let path: Vec<&str> = url.path().trim_matches('/').split('/').collect();
        match path[1..] {
            ["importar"] => {
                let statements: Vec<String> = request.json().await?;
                self.storage.transaction_sync(|| { for s in &statements { self.sql.exec(s, None)?; } Ok(()) })?;
                Response::ok(format!("{} bytes", self.sql.database_size()))
            }
            ["volcar", table] if table.bytes().all(|b| b.is_ascii_lowercase() || b == b'_') => {
                let rows: Vec<Value> = self.sql.exec(&format!("select * from {table} order by 1"), None)?.raw().map(|r| r.map(|r| r.into_iter().map(plain).collect())).collect::<Result<_>>()?;
                Response::from_json(&rows)
            }
            ["matches", id, "rounds"] => {
                let by = request.headers().get("x-quien")?.unwrap_or_default();
                let team = request.headers().get("x-equipo")?.is_some();
                let round = match round_of(&mut request, id, by).await { Ok(r) => r, Err(f) => return f.answer() };
                match self.record(&round, team) { Ok((id, winner)) => created(&round, id, winner), Err(f) => f.answer() }
            }
            _ => match read_query(&url) {
                Some((sql, with)) => match self.one(sql, with.into_iter().map(Into::into).collect())? { Some(text) => json_text(text), None => Fault::Detail(404, "Categoría no encontrada".into()).answer() },
                None => Response::error("no existe", 404),
            },
        }
    }
}

fn plain(v: SqlStorageValue) -> Value {
    match v { SqlStorageValue::Null => Value::Null, SqlStorageValue::Boolean(b) => b.into(), SqlStorageValue::Integer(i) => i.into(), SqlStorageValue::Float(f) => f.into(), SqlStorageValue::String(s) => s.into(), SqlStorageValue::Blob(_) => Value::Null }
}

impl Federacion {
    fn one(&self, sql: &str, with: Vec<SqlStorageValue>) -> Result<Option<String>> {
        match self.sql.exec(sql, with)?.raw().next() {
            Some(row) => Ok(match row?.into_iter().next() { Some(SqlStorageValue::String(s)) => Some(s), _ => None }),
            None => Ok(None),
        }
    }

    /// Sin ningún `await`: nadie más corre en este objeto entre leer la llave y escribirla. Es el FOR UPDATE, dado por el tipo de la función.
    fn record(&self, round: &juego::Round, team: bool) -> std::result::Result<(i64, Option<i32>), Fault> {
        if team || round.by != "admin" { may(self.one(ROLE, vec![round.by.clone().into()])?.as_deref())?; }
        let foto = self.one(juego::FOTO, vec![round.match_id.into()])?.ok_or_else(|| Fault::Detail(404, "Combate no encontrado".into()))?;
        let (_, writes, winner) = juego::record_round(&foto, round, &now())?;
        let id = self.storage.transaction_sync(|| {
            let mut id = 0;
            for write in writes {
                if let Some(Ok(row)) = self.sql.exec(write.sql, write.with)?.raw().next() && let Some(SqlStorageValue::Integer(new)) = row.first() { id = *new; }
            }
            Ok(id)
        })?;
        Ok((id, winner))
    }
}

// ---------------------------------------------------------------- lo mismo sobre D1

#[derive(Deserialize)]
struct J { j: String }
#[derive(Deserialize)]
struct Id { id: i64 }

async fn record_d1(db: &D1Database, round: &juego::Round, team: bool, guard: bool) -> std::result::Result<(i64, Option<i32>, u32), Fault> {
    for attempt in 1..=8 {
        let read = db.batch(vec![db.prepare(ROLE).bind(&juego::js(&[round.by.clone().into()]))?, db.prepare(juego::FOTO).bind(&juego::js(&[round.match_id.into()]))?]).await?;
        if team || round.by != "admin" { may(read[0].results::<J>()?.first().map(|r| r.j.as_str()))?; }
        let foto = read[1].results::<J>()?.pop().ok_or_else(|| Fault::Detail(404, "Combate no encontrado".into()))?.j;
        let (foto, writes, winner) = juego::record_round(&foto, round, &now())?;
        let mut batch = vec![];
        if guard {
            batch.push(db.prepare("update version_torneo set version=version+1 where tournament_id=? and version=?").bind(&juego::js(&[foto.tournament_id.into(), (foto.version as f64).into()]))?);
            batch.push(db.prepare("insert into guardia select null where changes()=0"));
        }
        let first = batch.len();
        for w in &writes { batch.push(db.prepare(w.sql).bind(&juego::js(&w.with))?); }
        match db.batch(batch).await {
            Ok(done) => return Ok((done[first].results::<Id>()?.first().map_or(0, |r| r.id), winner, attempt)),
            Err(why) if guard && why.to_string().contains("guardia.ok") => continue,
            Err(why) => return Err(why.into()),
        }
    }
    Err(Fault::Detail(503, "Demasiadas escrituras a la vez; prueba de nuevo".into()))
}

const PUBLICA: &str = include_str!("../clave_publica.pem");

#[event(fetch)]
async fn main(mut request: Request, env: Env, _context: Context) -> Result<Response> {
    let url = request.url()?;
    let path: Vec<&str> = url.path().trim_matches('/').split('/').collect();
    let object = || env.durable_object("FEDERACION")?.get_by_name_with_location_hint("unica", "enam");
    let query = |name: &str| url.query_pairs().find(|(k, _)| k == name).map(|(_, v)| v.into_owned());
    match path[..] {
        ["nada"] => Response::ok("ok"),
        ["rs256"] => {
            let mut rules = Validation::new(Algorithm::RS256);
            rules.set_audience(&["tkd"]);
            let key = DecodingKey::from_rsa_pem(PUBLICA.as_bytes()).map_err(|e| Error::RustError(e.to_string()))?;
            let times: u32 = query("veces").and_then(|v| v.parse().ok()).unwrap_or(1);
            let token = request.headers().get("x-token")?.unwrap_or_default();
            for _ in 0..times { if let Err(e) = decode::<Value>(&token, &key, &rules) { return Response::error(format!("{e}"), 401); } }
            Response::ok("válido")
        }
        ["argon2"] => {
            use argon2::{Argon2, PasswordHash, PasswordVerifier};
            let hash = request.headers().get("x-hash")?.unwrap_or_default();
            let hash = PasswordHash::new(&hash).map_err(|e| Error::RustError(e.to_string()))?;
            Response::ok(format!("{}", Argon2::default().verify_password(b"clave-de-prueba", &hash).is_ok()))
        }
        ["objeto", "matches", _, "rounds"] => {
            let (sub, team) = match who(&request, &env) { Ok(w) => w, Err(f) => return f.answer() };
            let mut inner = request.clone_mut()?;
            inner.headers_mut()?.set("x-quien", &sub)?;
            if team { inner.headers_mut()?.set("x-equipo", "1")?; } else { inner.headers_mut()?.delete("x-equipo")?; }
            object()?.fetch_with_request(inner).await
        }
        ["objeto", ..] => object()?.fetch_with_request(request).await,
        ["d1", "matches", id, "rounds"] => {
            let (sub, team) = match who(&request, &env) { Ok(w) => w, Err(f) => return f.answer() };
            let round = match round_of(&mut request, id, sub).await { Ok(r) => r, Err(f) => return f.answer() };
            match record_d1(&env.d1("D1")?, &round, team, query("guardia").as_deref() != Some("no")).await {
                Ok((id, winner, attempts)) => { let r = created(&round, id, winner)?; r.headers().set("x-intentos", &attempts.to_string())?; Ok(r) }
                Err(f) => f.answer(),
            }
        }
        ["d1", ..] => match read_query(&url) {
            Some((sql, with)) => {
                let with: Vec<SqlStorageValue> = with.into_iter().map(Into::into).collect();
                match env.d1("D1")?.prepare(sql).bind(&juego::js(&with))?.first::<String>(Some("j")).await? { Some(text) => json_text(text), None => Fault::Detail(404, "Categoría no encontrada".into()).answer() }
            }
            None => Response::error("no existe", 404),
        },
        _ => Response::error("no existe", 404),
    }
}
// 1
// 2
// 3
