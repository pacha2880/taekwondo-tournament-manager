use axum::{Json, http::{StatusCode, header::{ALLOW, WWW_AUTHENTICATE}}, response::{IntoResponse, Response}};
use serde_json::{Value, json};

#[derive(Debug)]
pub enum Fault { Detail(u16, String), Format(Vec<Value>), Unauthorized(&'static str), WrongMethod { sent: String, allowed: String }, Broken(String) }

pub fn refuse<T>(status: u16, text: impl Into<String>) -> Result<T, Fault> { Err(Fault::Detail(status, text.into())) }

impl IntoResponse for Fault {
    fn into_response(self) -> Response {
        let answer = |status, detail: Value| (StatusCode::from_u16(status).unwrap(), Json(json!({"detail": detail})));
        match self {
            Fault::Detail(status, text) => answer(status, text.into()).into_response(),
            Fault::Format(errors) => answer(422, errors.into()).into_response(),
            Fault::Unauthorized(text) => ([(WWW_AUTHENTICATE, "Bearer")], answer(401, text.into())).into_response(),
            Fault::WrongMethod { sent, allowed } => ([(ALLOW, allowed.clone())], answer(405, format!("Esta ruta no acepta {sent}; acepta {allowed}").into())).into_response(),
            Fault::Broken(why) => { eprintln!("{why}"); (StatusCode::INTERNAL_SERVER_ERROR, "Internal Server Error").into_response() }
        }
    }
}

impl From<sqlx::Error> for Fault {
    fn from(error: sqlx::Error) -> Self { Fault::Broken(error.to_string()) }
}
