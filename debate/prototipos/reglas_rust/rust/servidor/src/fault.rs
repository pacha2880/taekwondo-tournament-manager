use axum::{Json, http::{StatusCode, header::WWW_AUTHENTICATE}, response::{IntoResponse, Response}};
use reglas::Rejection;
use serde_json::{Value, json};

pub enum Fault { Detail(u16, String), Format(Vec<Value>), Unauthorized(&'static str), Broken(String) }

impl IntoResponse for Fault {
    fn into_response(self) -> Response {
        let answer = |status, detail: Value| (StatusCode::from_u16(status).unwrap(), Json(json!({"detail": detail})));
        match self {
            Fault::Detail(status, text) => answer(status, text.into()).into_response(),
            Fault::Format(errors) => answer(422, errors.into()).into_response(),
            Fault::Unauthorized(text) => ([(WWW_AUTHENTICATE, "Bearer")], answer(401, text.into())).into_response(),
            Fault::Broken(why) => { eprintln!("{why}"); (StatusCode::INTERNAL_SERVER_ERROR, "Internal Server Error").into_response() }
        }
    }
}

impl From<sqlx::Error> for Fault {
    fn from(error: sqlx::Error) -> Self { Fault::Broken(error.to_string()) }
}

impl From<Rejection> for Fault {
    fn from(why: Rejection) -> Self {
        let (status, text) = match why {
            Rejection::AlreadyFinished => (409, "El combate ya está finalizado".into()),
            Rejection::NotFought => (409, "Este combate no se pelea (pase directo, ganado sin pelear o sin combate): no admite rounds".into()),
            Rejection::WithoutBothAthletes => (400, "El combate todavía no tiene ambos atletas definidos".into()),
            Rejection::RoundOutOfOrder { expected, sent } => (409, format!("El round que sigue es el {expected}, no el {sent}; recargá el combate")),
            Rejection::TiedRound => (422, "Un round no puede terminar en empate".into()),
            other => return Fault::Broken(format!("rechazo sin texto en esta ruta: {other:?}")),
        };
        Fault::Detail(status, text)
    }
}
