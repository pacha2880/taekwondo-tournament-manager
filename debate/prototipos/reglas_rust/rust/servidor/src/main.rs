mod access;
mod fault;
mod input;
mod store;

use std::{env, sync::Arc};

use axum::{Json, Router, body::Bytes, extract::{Path, State}, http::{HeaderMap, StatusCode, header::CONTENT_TYPE}, routing::{get, post}};
use fault::Fault;
use reglas::Points;
use serde::Serialize;
use sqlx::{PgPool, postgres::PgPoolOptions};

#[derive(Clone)]
struct App { db: PgPool, keys: Arc<access::Keys> }

#[derive(Serialize)]
struct RoundScoreRead { round_number: i32, red_points: i32, blue_points: i32, id: i32, match_id: i32, round_winner_id: Option<i32> }

async fn create_round_score(State(app): State<App>, Path(match_id): Path<String>, headers: HeaderMap, body: Bytes) -> Result<(StatusCode, Json<RoundScoreRead>), Fault> {
    let body = input::parse(&body, headers.get(CONTENT_TYPE).and_then(|h| h.to_str().ok()).unwrap_or("")).map_err(Fault::Format)?;
    let username = access::control_table(&app.db, &app.keys, &headers).await?;
    let mut errors = vec![];
    let match_id = input::int4(&match_id.into(), &["path", "match_id"], i32::MIN as i64, &mut errors);
    let sent = input::round_score(body, &mut errors);
    if !errors.is_empty() { return Err(Fault::Format(errors)); }

    let mut db = app.db.begin().await?;
    let status = sqlx::query_scalar!(
        r#"select status::text as "status!" from tournaments where id=(select b.tournament_id from matches m join brackets b on b.id=m.bracket_id where m.id=$1) for update"#, match_id
    ).fetch_optional(&mut *db).await?.ok_or_else(|| Fault::Detail(404, "Combate no encontrado".into()))?;
    if status != "IN_PROGRESS" { return Err(Fault::Detail(409, "Solo se pueden cargar resultados con el torneo en curso".into())); }

    let store::Stored { mut bracket, ids } = store::bracket_of(&mut db, match_id).await?;
    let before = bracket.clone();
    let at = ids.iter().position(|&id| id == match_id).expect("la llave trae el combate");
    let points = Points { red: sent.red_points, blue: sent.blue_points };
    bracket.record_round(at, sent.round_number, points, chrono::Utc::now().timestamp_micros())?;
    let winner = before.matches[at].round_winner(points);
    let id = sqlx::query_scalar!(
        "insert into round_scores (match_id, round_number, red_points, blue_points, round_winner_id, recorded_by) values ($1,$2,$3,$4,$5,$6) returning id",
        match_id, sent.round_number, sent.red_points, sent.blue_points, winner, username
    ).fetch_one(&mut *db).await?;
    store::save_changed_matches(&mut db, &ids, &before, &bracket).await?;
    db.commit().await?;
    Ok((StatusCode::CREATED, Json(RoundScoreRead { round_number: sent.round_number, red_points: sent.red_points, blue_points: sent.blue_points, id, match_id, round_winner_id: winner })))
}

#[tokio::main]
async fn main() {
    let url = env::var("DATABASE_URL").expect("falta DATABASE_URL").replace("+psycopg", "");
    let secret = env::var("SECRET_KEY").expect("falta SECRET_KEY");
    let keys = access::Keys { secret: jsonwebtoken::DecodingKey::from_secret(secret.as_bytes()), admin: env::var("ADMIN_USERNAME").unwrap_or("admin".into()) };
    let db = PgPoolOptions::new().max_connections(10).connect(&url).await.expect("no hay base");
    let app = Router::new().route("/health", get(|| async { "ok" })).route("/api/v1/matches/{match_id}/rounds", post(create_round_score)).with_state(App { db, keys: Arc::new(keys) });
    let port = env::args().nth(1).expect("falta el puerto");
    let listener = tokio::net::TcpListener::bind(format!("127.0.0.1:{port}")).await.expect("puerto ocupado");
    axum::serve(listener, app).await.expect("el servidor falló");
}
