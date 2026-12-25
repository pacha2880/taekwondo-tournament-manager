use axum::http::{HeaderMap, header::AUTHORIZATION};
use chrono::NaiveDateTime;
use jsonwebtoken::{Algorithm, DecodingKey, Validation, decode, errors::ErrorKind};
use serde::Deserialize;
use serde_json::Value;
use sqlx::{PgConnection, PgPool};

use crate::falla::{Fault, refuse};

#[derive(Deserialize)]
struct Claims { sub: String, #[serde(default)] team: Value, #[serde(default)] iat: f64 }

pub struct Keys { pub secret: DecodingKey, pub admin: String }

#[derive(Clone, Copy, PartialEq)]
pub enum Permission { Public, OptionalToken, Role(&'static str) }

#[derive(Clone)]
pub struct Caller { pub username: String, pub is_admin: bool }

const CLOCK_SKEW_SECONDS: u64 = 30;

fn claims_of(keys: &Keys, token: &str) -> Result<Claims, Fault> {
    let mut rules = Validation::new(Algorithm::HS256);
    rules.leeway = CLOCK_SKEW_SECONDS;
    rules.validate_nbf = true;
    rules.set_required_spec_claims(&["exp", "sub"]);
    let claims = decode::<Claims>(token, &keys.secret, &rules).map_err(|why| match why.kind() {
        ErrorKind::ExpiredSignature => Fault::Unauthorized("El token venció; inicia sesión de nuevo"),
        _ => Fault::Unauthorized("Token inválido"),
    })?.claims;
    let from_the_future = claims.iat > (chrono::Utc::now().timestamp() + CLOCK_SKEW_SECONDS as i64) as f64;
    if from_the_future { Err(Fault::Unauthorized("Token inválido")) } else { Ok(claims) }
}

fn is_true_in_python(value: &Value) -> bool {
    match value {
        Value::Null => false,
        Value::Bool(yes) => *yes,
        Value::Number(number) => number.as_f64() != Some(0.0),
        Value::String(text) => !text.is_empty(),
        Value::Array(items) => !items.is_empty(),
        Value::Object(fields) => !fields.is_empty(),
    }
}

pub async fn authorize(db: &PgPool, keys: &Keys, headers: &HeaderMap, needed: Permission) -> Result<Caller, Fault> {
    let nobody = Caller { username: String::new(), is_admin: false };
    if needed == Permission::Public { return Ok(nobody); }
    let sent = headers.get(AUTHORIZATION).and_then(|h| h.to_str().ok()).unwrap_or("");
    let (scheme, token) = sent.split_once(' ').unwrap_or((sent, ""));
    if !scheme.eq_ignore_ascii_case("bearer") {
        return if needed == Permission::OptionalToken { Ok(nobody) } else { Err(Fault::Unauthorized("No autenticado: falta el token de acceso")) };
    }
    let claims = claims_of(keys, token)?;
    if !is_true_in_python(&claims.team) && claims.sub == keys.admin { return Ok(Caller { username: claims.sub, is_admin: true }); }
    let user = sqlx::query!(
        r#"select u.is_active, array(select r.role::text from team_user_roles r where r.user_id=u.id) as "roles!: Vec<String>" from team_users u where u.username=$1"#, claims.sub
    ).fetch_optional(db).await?.filter(|user| user.is_active).ok_or(Fault::Unauthorized("Token inválido"))?;
    let has = |role: &str| user.roles.iter().any(|own| own == role);
    match needed {
        Permission::Role(role) if !has("ADMIN") && !has(role) => refuse(403, "No tienes permiso para esta acción"),
        _ => Ok(Caller { username: claims.sub, is_admin: has("ADMIN") }),
    }
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Status { Draft, RegistrationOpen, WeighIn, InProgress, Finished }

pub struct Tournament { pub id: i32, pub stored_as_draft: bool, pub status: Status, pub correction_window_minutes: i32, pub points: [i32; 5] }

impl Tournament {
    pub fn has_results(&self) -> bool { matches!(self.status, Status::InProgress | Status::Finished) }
    pub fn require_in_progress(&self, detail: &str) -> Result<(), Fault> {
        if self.status == Status::InProgress { Ok(()) } else { refuse(409, detail) }
    }
}

pub async fn tournament(db: &mut PgConnection, id: i32, now: NaiveDateTime) -> Result<Option<Tournament>, Fault> {
    let row = sqlx::query!(
        r#"select status::text as "status!", registration_deadline, correction_window_minutes, points_gold, points_silver, points_bronze, points_without_fight, points_festival
           from tournaments where id=$1"#, id
    ).fetch_optional(db).await?;
    row.map(|row| Ok(Tournament {
        id, stored_as_draft: row.status == "DRAFT", correction_window_minutes: row.correction_window_minutes,
        points: [row.points_gold, row.points_silver, row.points_bronze, row.points_without_fight, row.points_festival],
        status: match row.status.as_str() {
            "DRAFT" => Status::Draft,
            "REGISTRATION_OPEN" if row.registration_deadline.is_some_and(|deadline| now >= deadline) => Status::WeighIn,
            "REGISTRATION_OPEN" => Status::RegistrationOpen,
            "WEIGH_IN" => Status::WeighIn,
            "IN_PROGRESS" => Status::InProgress,
            "FINISHED" => Status::Finished,
            other => return Err(Fault::Broken(format!("estado de torneo desconocido: {other}"))),
        },
    })).transpose()
}

pub async fn visible_tournament(db: &mut PgConnection, id: i32, now: NaiveDateTime, is_admin: bool, not_found: &str) -> Result<Tournament, Fault> {
    match tournament(db, id, now).await? {
        Some(tournament) if is_admin || !tournament.stored_as_draft => Ok(tournament),
        _ => refuse(404, not_found),
    }
}

pub async fn lock_tournament(db: &mut PgConnection, id: i32, now: NaiveDateTime) -> Result<Tournament, Fault> {
    sqlx::query!("select id from tournaments where id=$1 for update", id).fetch_optional(&mut *db).await?;
    tournament(db, id, now).await?.ok_or_else(|| Fault::Detail(404, "Torneo no encontrado".into()))
}
