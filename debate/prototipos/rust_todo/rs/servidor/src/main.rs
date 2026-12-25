mod acceso;
mod contrato;
mod falla;
mod instante;
mod json_roto;
mod numeros;
mod poomsae;
mod resultados;

use std::{env, sync::Arc};

use acceso::{Permission, authorize};
use axum::{Json, Router, body::Bytes, extract::State, http::{HeaderMap, Method, StatusCode, Uri, header::CONTENT_TYPE}, response::{IntoResponse, Response}, routing::get};
use chrono::NaiveDateTime;
use contrato::{Found, find};
use falla::{Fault, refuse};
use serde::de::DeserializeOwned;
use serde_json::Value;
use sqlx::{PgPool, postgres::PgPoolOptions};

#[derive(Clone)]
struct App { db: PgPool, keys: Arc<acceso::Keys>, only_format: bool, clock_from_header: bool }

const NOT_PORTED: &str = "sin portar";

fn permission_of(operation: &str) -> Permission {
    match operation {
        "record_score" | "mark_absence" | "clear_absence" => Permission::Role("CONTROL_TABLE"),
        "get_poomsae_ranking" => Permission::OptionalToken,
        "list_tournament_podiums" | "get_tournament_ranking" => Permission::Public,
        _ => Permission::Role("ADMIN"),
    }
}

fn typed<T: DeserializeOwned>(clean: Value) -> Result<T, Fault> { serde_json::from_value(clean).map_err(|why| Fault::Broken(format!("el contrato no coincide con el tipo: {why}"))) }

async fn handle(State(app): State<App>, method: Method, uri: Uri, headers: HeaderMap, body: Bytes) -> Result<Response, Fault> {
    let (operation, path) = match find(method.as_str(), uri.path()) {
        Found::Operation(operation, path) => (operation, path),
        Found::WrongMethod(allowed) => return Err(Fault::WrongMethod { sent: method.to_string(), allowed }),
        Found::Nothing => return refuse(404, "No existe esa ruta"),
    };
    let body = operation.read_body(&body, headers.get(CONTENT_TYPE).and_then(|h| h.to_str().ok()).unwrap_or("")).map_err(Fault::Format)?;
    if app.only_format {
        let input = operation.check(&path, uri.query().unwrap_or(""), body).map_err(Fault::Format)?;
        return Ok((StatusCode::OK, Json(input.body)).into_response());
    }
    let caller = authorize(&app.db, &app.keys, &headers, permission_of(operation.id)).await?;
    let input = operation.check(&path, uri.query().unwrap_or(""), body).map_err(Fault::Format)?;
    let id = |name: &str| input.params.get(name).and_then(Value::as_i64).unwrap_or(0) as i32;
    let now = match headers.get("x-ahora").filter(|_| app.clock_from_header).and_then(|h| h.to_str().ok()) {
        Some(text) => NaiveDateTime::parse_from_str(text, "%Y-%m-%dT%H:%M:%S%.f").map_err(|why| Fault::Broken(why.to_string()))?,
        None => chrono::DateTime::from_timestamp_micros(chrono::Utc::now().timestamp_micros()).unwrap().naive_utc(),
    };
    let mut db = app.db.begin().await?;
    let answer = match operation.id {
        "record_score" => Json(poomsae::record_score(&mut db, id("registration_id"), typed(input.body)?, &caller.username, now).await?).into_response(),
        "mark_absence" => Json(poomsae::mark_absence(&mut db, id("registration_id"), typed(input.body)?, now).await?).into_response(),
        "clear_absence" => { poomsae::clear_absence(&mut db, id("registration_id"), now).await?; StatusCode::NO_CONTENT.into_response() }
        "create_poomsae_score_correction" => match poomsae::correct_score(&mut db, id("registration_id"), typed(input.body)?, &caller.username, now).await? {
            Some(score) => Json(score).into_response(),
            None => StatusCode::NO_CONTENT.into_response(),
        },
        "list_poomsae_score_corrections" => Json(poomsae::list_corrections(&mut db, id("registration_id")).await?).into_response(),
        "get_poomsae_ranking" => Json(poomsae::ranking(&mut db, id("category_id"), caller.is_admin, now).await?).into_response(),
        "list_tournament_podiums" => Json(resultados::podiums(&mut db, id("tournament_id"), now).await?).into_response(),
        "get_tournament_ranking" => Json(resultados::club_ranking(&mut db, id("tournament_id"), now).await?).into_response(),
        _ => return refuse(501, NOT_PORTED),
    };
    db.commit().await?;
    Ok(answer)
}

#[tokio::main]
async fn main() {
    let setting = |name: &str| env::var(name).unwrap_or_else(|_| panic!("falta {name}"));
    let keys = acceso::Keys { secret: jsonwebtoken::DecodingKey::from_secret(setting("SECRET_KEY").as_bytes()), admin: env::var("ADMIN_USERNAME").unwrap_or("admin".into()) };
    let db = PgPoolOptions::new().max_connections(10).connect_lazy(&setting("DATABASE_URL").replace("+psycopg", "")).expect("DATABASE_URL no sirve");
    let app = App { db, keys: Arc::new(keys), only_format: env::var("SOLO_FORMATO").is_ok(), clock_from_header: env::var("RELOJ_DE_PRUEBA").is_ok() };
    let openapi = || async { ([(CONTENT_TYPE, "application/json")], contrato::TEXT) };
    let router = Router::new().route("/openapi.json", get(openapi)).fallback(handle).with_state(app);
    let port = env::args().nth(1).expect("falta el puerto");
    let listener = tokio::net::TcpListener::bind(format!("127.0.0.1:{port}")).await.expect("puerto ocupado");
    axum::serve(listener, router).await.expect("el servidor falló");
}
