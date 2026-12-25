use std::{collections::HashMap, env, sync::LazyLock};

use axum::{Json, Router, extract::{Path, Query, State}, http::{HeaderName, StatusCode, header::CONTENT_TYPE}, routing::get};
use chrono::{NaiveDate, NaiveDateTime};
use serde::{Deserialize, Serialize, Serializer};
use sqlx::{AssertSqlSafe, FromRow, PgPool, postgres::PgPoolOptions};

static QUERIES: LazyLock<HashMap<&'static str, &'static str>> = LazyLock::new(|| {
    include_str!("../../consultas.sql").split("-- ").skip(1).filter_map(|part| part.split_once('\n')).map(|(name, sql)| (name.trim(), sql)).collect()
});

type Failure = (StatusCode, Json<HashMap<&'static str, String>>);

fn failure(status: StatusCode, detail: impl ToString) -> Failure {
    (status, Json(HashMap::from([("detail", detail.to_string())])))
}

fn broken(error: sqlx::Error) -> Failure {
    failure(StatusCode::INTERNAL_SERVER_ERROR, error)
}

fn utc<S: Serializer>(moment: &Option<NaiveDateTime>, serializer: S) -> Result<S::Ok, S::Error> {
    match moment {
        Some(value) => serializer.collect_str(&format_args!("{}Z", value.format("%Y-%m-%dT%H:%M:%S%.f"))),
        None => serializer.serialize_none(),
    }
}

#[derive(Serialize, FromRow, Clone)]
struct Category {
    id: i32, tournament_id: i32, discipline: String, gender: String, age_label: String, min_age: i32, max_age: Option<i32>, weight_label: String,
    min_weight: Option<f64>, max_weight: Option<f64>, rounds_to_win: i32, grade_group_id: Option<i32>, grade_group_name: Option<String>, name: String,
    has_bracket: bool, is_festival: bool, area_id: Option<i32>,
}

#[derive(FromRow)]
struct BracketRow { id: i32, category_id: Option<i32>, tournament_id: i32, name: Option<String>, size: i32, generated_at: NaiveDateTime }

#[derive(Serialize)]
struct Bracket { id: i32, category_id: Option<i32>, tournament_id: i32, name: Option<String>, size: i32, generated_at: NaiveDateTime, matches: Vec<Match> }

#[derive(Serialize, FromRow)]
struct RoundScore { id: i32, match_id: i32, round_number: i32, red_points: i32, blue_points: i32, round_winner_id: Option<i32> }

#[derive(Serialize, FromRow)]
struct Match {
    id: i32, round_number: i32, slot: i32, athlete_red_id: Option<i32>, athlete_blue_id: Option<i32>, athlete_red_name: Option<String>,
    athlete_blue_name: Option<String>, athlete_red_disqualified: bool, athlete_blue_disqualified: bool, winner_id: Option<i32>, winner_name: Option<String>,
    next_match_id: Option<i32>, forfeited_athlete_id: Option<i32>, status: String, area_id: Option<i32>, queue_position: Option<i32>, phase: Option<String>,
    red_inspected: bool, blue_inspected: bool, #[serde(serialize_with = "utc")] finished_at: Option<NaiveDateTime>, win_method: Option<String>,
    #[sqlx(skip)] round_scores: Vec<RoundScore>, #[sqlx(skip)] in_combat: bool,
}

#[derive(FromRow)]
struct RegistrationRow {
    id: i32, athlete_id: i32, category_id: i32, weigh_in_status: String, poomsae_absence: Option<String>, first_weight_kg: Option<f64>,
    second_weight_kg: Option<f64>, registered_by_account_id: Option<i32>, athlete_name: String, ci: Option<String>, birth_date: NaiveDate, gender: String,
    grade: String, weight_kg: f64, height_cm: Option<i32>, club_id: i32, club_name: String, account_id: Option<i32>,
}

#[derive(Serialize)]
struct Club { id: i32, name: String }

#[derive(Serialize)]
struct Athlete {
    id: i32, name: String, ci: Option<String>, birth_date: NaiveDate, gender: String, grade: String, weight_kg: f64, height_cm: Option<i32>, club_id: i32,
    club: Club, account_id: Option<i32>,
}

#[derive(Serialize)]
struct Registration<'a> {
    id: i32, athlete_id: i32, category_id: i32, weigh_in_status: String, poomsae_absence: Option<String>, first_weight_kg: Option<f64>,
    second_weight_kg: Option<f64>, registered_by_account_id: Option<i32>, athlete: Athlete, category: &'a Category,
}

#[derive(Deserialize)]
struct Filter { tournament_id: i32, #[serde(default)] has_registrants: bool }

async fn load_categories(db: &PgPool, tournament_id: i32, has_registrants: bool) -> Result<Vec<Category>, Failure> {
    sqlx::query_as(AssertSqlSafe(QUERIES["categorias"])).bind(tournament_id).bind(has_registrants).fetch_all(db).await.map_err(broken)
}

async fn categories(State(db): State<PgPool>, Query(filter): Query<Filter>) -> Result<Json<Vec<Category>>, Failure> {
    Ok(Json(load_categories(&db, filter.tournament_id, filter.has_registrants).await?))
}

async fn bracket(State(db): State<PgPool>, Path(category_id): Path<i32>) -> Result<Json<Bracket>, Failure> {
    let found: Option<BracketRow> = sqlx::query_as(AssertSqlSafe(QUERIES["llave"])).bind(category_id).fetch_optional(&db).await.map_err(broken)?;
    let row = found.ok_or_else(|| failure(StatusCode::NOT_FOUND, "Esta categoría todavía no tiene una llave"))?;
    let mut matches: Vec<Match> = sqlx::query_as(AssertSqlSafe(QUERIES["combates"])).bind(row.id).bind(category_id).fetch_all(&db).await.map_err(broken)?;
    let scores: Vec<RoundScore> = sqlx::query_as(AssertSqlSafe(QUERIES["rounds"])).bind(row.id).fetch_all(&db).await.map_err(broken)?;
    let mut by_match: HashMap<i32, Vec<RoundScore>> = HashMap::new();
    for score in scores {
        by_match.entry(score.match_id).or_default().push(score);
    }
    for item in &mut matches {
        item.round_scores = by_match.remove(&item.id).unwrap_or_default();
        item.in_combat = item.status == "pending" && !item.round_scores.is_empty();
    }
    let BracketRow { id, category_id, tournament_id, name, size, generated_at } = row;
    Ok(Json(Bracket { id, category_id, tournament_id, name, size, generated_at, matches }))
}

async fn registrations(State(db): State<PgPool>, Query(filter): Query<Filter>) -> Result<([(HeaderName, &'static str); 1], Vec<u8>), Failure> {
    let by_id: HashMap<i32, Category> = load_categories(&db, filter.tournament_id, true).await?.into_iter().map(|c| (c.id, c)).collect();
    let rows: Vec<RegistrationRow> = sqlx::query_as(AssertSqlSafe(QUERIES["inscripciones"])).bind(filter.tournament_id).fetch_all(&db).await.map_err(broken)?;
    let result: Vec<Registration> = rows
        .into_iter()
        .map(|r| Registration {
            id: r.id, athlete_id: r.athlete_id, category_id: r.category_id, weigh_in_status: r.weigh_in_status, poomsae_absence: r.poomsae_absence,
            first_weight_kg: r.first_weight_kg, second_weight_kg: r.second_weight_kg, registered_by_account_id: r.registered_by_account_id,
            athlete: Athlete {
                id: r.athlete_id, name: r.athlete_name, ci: r.ci, birth_date: r.birth_date, gender: r.gender, grade: r.grade, weight_kg: r.weight_kg,
                height_cm: r.height_cm, club_id: r.club_id, club: Club { id: r.club_id, name: r.club_name }, account_id: r.account_id,
            },
            category: &by_id[&r.category_id],
        })
        .collect();
    serde_json::to_vec(&result).map(|body| ([(CONTENT_TYPE, "application/json")], body)).map_err(|error| failure(StatusCode::INTERNAL_SERVER_ERROR, error))
}

#[tokio::main]
async fn main() {
    let url = env::var("DATABASE_URL").expect("falta DATABASE_URL").replace("+psycopg", "");
    let pool = PgPoolOptions::new().max_connections(15).connect(&url).await.expect("no hay base");
    let app = Router::new()
        .route("/health", get(|| async { "ok" }))
        .route("/sql/categories", get(categories))
        .route("/sql/categories/{category_id}/bracket", get(bracket))
        .route("/sql/registrations", get(registrations))
        .with_state(pool);
    let port = env::args().nth(1).expect("falta el puerto");
    let listener = tokio::net::TcpListener::bind(format!("127.0.0.1:{port}")).await.expect("puerto ocupado");
    axum::serve(listener, app).await.expect("el servidor falló");
}
