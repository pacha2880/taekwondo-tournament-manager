use axum::http::{HeaderMap, header::AUTHORIZATION};
use jsonwebtoken::{Algorithm, DecodingKey, Validation, decode, errors::ErrorKind};
use serde::Deserialize;
use serde_json::Value;
use sqlx::PgPool;

use crate::fault::Fault;

#[derive(Deserialize)]
struct Claims { sub: String, #[serde(default)] team: Value, #[serde(default)] iat: f64 }

pub struct Keys { pub secret: DecodingKey, pub admin: String }

const CLOCK_SKEW_SECONDS: u64 = 30;
const NOT_ALLOWED: &str = "No tienes permiso para esta acción";

pub async fn control_table(db: &PgPool, keys: &Keys, headers: &HeaderMap) -> Result<String, Fault> {
    let sent = headers.get(AUTHORIZATION).and_then(|h| h.to_str().ok()).unwrap_or("");
    let (scheme, token) = sent.split_once(' ').unwrap_or((sent, ""));
    if !scheme.eq_ignore_ascii_case("bearer") { return Err(Fault::Unauthorized("No autenticado: falta el token de acceso")); }
    let mut rules = Validation::new(Algorithm::HS256);
    rules.leeway = CLOCK_SKEW_SECONDS;
    rules.validate_nbf = true;
    rules.set_required_spec_claims(&["exp", "sub"]);
    let claims = decode::<Claims>(token, &keys.secret, &rules).map_err(|why| match why.kind() {
        ErrorKind::ExpiredSignature => Fault::Unauthorized("El token venció; inicia sesión de nuevo"),
        _ => Fault::Unauthorized("Token inválido"),
    })?.claims;
    if claims.iat > (chrono::Utc::now().timestamp() + CLOCK_SKEW_SECONDS as i64) as f64 { return Err(Fault::Unauthorized("Token inválido")); }
    let team = match &claims.team {
        Value::Null => false,
        Value::Bool(yes) => *yes,
        Value::Number(number) => number.as_f64() != Some(0.0),
        Value::String(text) => !text.is_empty(),
        Value::Array(items) => !items.is_empty(),
        Value::Object(fields) => !fields.is_empty(),
    };
    if !team && claims.sub == keys.admin { return Ok(claims.sub); }
    let user = sqlx::query!(
        r#"select u.is_active, coalesce(bool_or(r.role in ('ADMIN','CONTROL_TABLE')), false) as "allowed!"
           from team_users u left join team_user_roles r on r.user_id=u.id where u.username=$1 group by u.id"#, claims.sub
    ).fetch_optional(db).await?;
    match user {
        Some(user) if user.is_active => if user.allowed { Ok(claims.sub) } else { Err(Fault::Detail(403, NOT_ALLOWED.into())) },
        _ => Err(Fault::Unauthorized("Token inválido")),
    }
}
