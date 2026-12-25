use chrono::{NaiveDateTime, TimeDelta};
use serde::{Deserialize, Serialize};
use sqlx::PgConnection;

use crate::{acceso::{Status, Tournament, lock_tournament, visible_tournament}, falla::{Fault, refuse}, instante::Utc};

#[derive(Clone, Copy, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Absence { NoShow, Withdrawn }

impl Absence {
    fn column(self) -> &'static str { match self { Absence::NoShow => "NO_SHOW", Absence::Withdrawn => "WITHDRAWN" } }
    fn stored(text: &str) -> Absence { if text == "NO_SHOW" { Absence::NoShow } else { Absence::Withdrawn } }
}

#[derive(Deserialize)]
pub struct PoomsaeScoreCreate { score: f64 }
#[derive(Deserialize)]
pub struct PoomsaeScoreCorrectionCreate { score: Option<f64> }
#[derive(Deserialize)]
pub struct PoomsaeAbsenceCreate { reason: Absence }

#[derive(Serialize)]
pub struct CorrectionRead { corrected_by: String, corrected_at: Utc, previous_score: f64 }
#[derive(Serialize)]
pub struct ScoreRead { registration_id: i32, score: f64, recorded_by: String, recorded_at: Utc, corrections: Vec<CorrectionRead> }
#[derive(Serialize)]
pub struct AbsenceRead { registration_id: i32, reason: Absence }
#[derive(Serialize)]
pub struct RankingEntryRead { registration_id: i32, athlete_id: i32, name: String, club_name: String, score: Option<f64>, place: Option<usize>, absence: Option<Absence> }

struct Competitor { category_id: i32, score: Option<f64>, recorded_at: Option<NaiveDateTime>, is_absent: bool, tournament: Tournament }

const NOT_FOUND: &str = "Inscripción no encontrada";

async fn lock_in_progress(db: &mut PgConnection, id: i32, now: NaiveDateTime, not_in_progress: &str) -> Result<Competitor, Fault> {
    let tournament_id = sqlx::query_scalar!("select c.tournament_id from registrations r join categories c on c.id=r.category_id where r.id=$1", id)
        .fetch_optional(&mut *db).await?.ok_or_else(|| Fault::Detail(404, NOT_FOUND.into()))?;
    let tournament = lock_tournament(db, tournament_id, now).await?;
    let row = sqlx::query!(
        r#"select r.category_id, c.discipline='POOMSAE' as "is_poomsae!", r.poomsae_absence is not null as "is_absent!", s.score::float8 as "score?", s.recorded_at as "recorded_at?"
           from registrations r join categories c on c.id=r.category_id left join poomsae_scores s on s.registration_id=r.id where r.id=$1"#, id
    ).fetch_optional(&mut *db).await?.ok_or_else(|| Fault::Detail(404, NOT_FOUND.into()))?;
    if !row.is_poomsae { return refuse(422, "La inscripción no es de poomsae"); }
    tournament.require_in_progress(not_in_progress)?;
    Ok(Competitor { category_id: row.category_id, score: row.score, recorded_at: row.recorded_at, is_absent: row.is_absent, tournament })
}

fn same_score(a: f64, b: f64) -> bool { (a - b).abs() < 0.00005 }

async fn reject_tied_score(db: &mut PgConnection, id: i32, category_id: i32, score: f64) -> Result<(), Fault> {
    let others = sqlx::query_scalar!(
        r#"select s.score::float8 as "score!" from poomsae_scores s join registrations r on r.id=s.registration_id where r.category_id=$1 and r.id<>$2"#, category_id, id
    ).fetch_all(db).await?;
    if others.into_iter().any(|other| same_score(score, other)) { return refuse(422, "Otro competidor de la categoría ya tiene ese puntaje: cargá el del desempate"); }
    Ok(())
}

pub async fn record_score(db: &mut PgConnection, id: i32, sent: PoomsaeScoreCreate, username: &str, now: NaiveDateTime) -> Result<ScoreRead, Fault> {
    let competitor = lock_in_progress(db, id, now, "El puntaje de poomsae solo se carga con el torneo en curso").await?;
    match competitor.score {
        Some(recorded) if same_score(recorded, sent.score) => return score_read(db, id).await,
        Some(_) => return refuse(409, "El competidor ya tiene puntaje: lo corrige el admin"),
        None if competitor.is_absent => return refuse(409, "El competidor está marcado ausente: quitá la marca para cargarle puntaje"),
        None => reject_tied_score(db, id, competitor.category_id, sent.score).await?,
    }
    sqlx::query!("insert into poomsae_scores (registration_id, score, recorded_by, recorded_at) values ($1, ($2::float8)::numeric, $3, $4)", id, sent.score, username, now).execute(&mut *db).await?;
    score_read(db, id).await
}

pub async fn mark_absence(db: &mut PgConnection, id: i32, sent: PoomsaeAbsenceCreate, now: NaiveDateTime) -> Result<AbsenceRead, Fault> {
    let competitor = lock_in_progress(db, id, now, "El ausente de poomsae solo se marca con el torneo en curso").await?;
    if competitor.score.is_some() { return refuse(409, "El competidor ya tiene puntaje: el admin lo corrige a nulo primero"); }
    sqlx::query!("update registrations set poomsae_absence=$2 where id=$1", id, sent.reason.column()).execute(db).await?;
    Ok(AbsenceRead { registration_id: id, reason: sent.reason })
}

pub async fn clear_absence(db: &mut PgConnection, id: i32, now: NaiveDateTime) -> Result<(), Fault> {
    lock_in_progress(db, id, now, "El ausente de poomsae solo se quita con el torneo en curso").await?;
    sqlx::query!("update registrations set poomsae_absence=null where id=$1", id).execute(db).await?;
    Ok(())
}

pub async fn correct_score(db: &mut PgConnection, id: i32, sent: PoomsaeScoreCorrectionCreate, username: &str, now: NaiveDateTime) -> Result<Option<ScoreRead>, Fault> {
    let competitor = lock_in_progress(db, id, now, "Solo se puede corregir un puntaje con el torneo en curso").await?;
    let (Some(previous), Some(recorded_at)) = (competitor.score, competitor.recorded_at) else { return refuse(409, "El competidor no tiene puntaje que corregir") };
    if now - recorded_at > TimeDelta::minutes(competitor.tournament.correction_window_minutes.into()) { return refuse(409, "Pasó el plazo para corregir este puntaje"); }
    if let Some(score) = sent.score { reject_tied_score(db, id, competitor.category_id, score).await?; }
    sqlx::query!("insert into poomsae_score_corrections (registration_id, corrected_by, corrected_at, previous_score) values ($1, $2, $3, ($4::float8)::numeric)", id, username, now, previous).execute(&mut *db).await?;
    let Some(score) = sent.score else {
        sqlx::query!("delete from poomsae_scores where registration_id=$1", id).execute(db).await?;
        return Ok(None);
    };
    sqlx::query!("update poomsae_scores set score=($2::float8)::numeric where registration_id=$1", id, score).execute(&mut *db).await?;
    score_read(db, id).await.map(Some)
}

async fn score_read(db: &mut PgConnection, id: i32) -> Result<ScoreRead, Fault> {
    let row = sqlx::query!(r#"select score::float8 as "score!", recorded_by, recorded_at from poomsae_scores where registration_id=$1"#, id).fetch_one(&mut *db).await?;
    let corrections = corrections_of(db, id).await?;
    Ok(ScoreRead { registration_id: id, score: row.score, recorded_by: row.recorded_by, recorded_at: Utc(row.recorded_at), corrections })
}

async fn corrections_of(db: &mut PgConnection, id: i32) -> Result<Vec<CorrectionRead>, Fault> {
    let rows = sqlx::query!(
        r#"select corrected_by, corrected_at, previous_score::float8 as "previous_score!" from poomsae_score_corrections where registration_id=$1 order by corrected_at, id"#, id
    ).fetch_all(db).await?;
    Ok(rows.into_iter().map(|r| CorrectionRead { corrected_by: r.corrected_by, corrected_at: Utc(r.corrected_at), previous_score: r.previous_score }).collect())
}

pub async fn list_corrections(db: &mut PgConnection, id: i32) -> Result<Vec<CorrectionRead>, Fault> {
    if sqlx::query_scalar!("select id from registrations where id=$1", id).fetch_optional(&mut *db).await?.is_none() { return refuse(404, NOT_FOUND); }
    corrections_of(db, id).await
}

pub async fn ranking(db: &mut PgConnection, category_id: i32, is_admin: bool, now: NaiveDateTime) -> Result<Vec<RankingEntryRead>, Fault> {
    const NO_CATEGORY: &str = "Categoría no encontrada";
    let category = sqlx::query!(r#"select tournament_id, discipline='POOMSAE' as "is_poomsae!" from categories where id=$1"#, category_id)
        .fetch_optional(&mut *db).await?.ok_or_else(|| Fault::Detail(404, NO_CATEGORY.into()))?;
    let tournament = visible_tournament(db, category.tournament_id, now, is_admin, NO_CATEGORY).await?;
    if !is_admin && !matches!(tournament.status, Status::WeighIn | Status::InProgress | Status::Finished) {
        return refuse(403, "La lista de inscritos se publica al cerrar las inscripciones");
    }
    if !category.is_poomsae { return refuse(422, "La categoría no es de poomsae"); }
    let rows = sqlx::query!(
        r#"select r.id, r.athlete_id, a.name, k.name as club_name, s.score::float8 as "score?", r.poomsae_absence
           from registrations r join athletes a on a.id=r.athlete_id join clubs k on k.id=a.club_id left join poomsae_scores s on s.registration_id=r.id
           where r.category_id=$1 order by s.score desc nulls last, r.poomsae_absence is not null, a.name, a.id"#, category_id
    ).fetch_all(db).await?;
    Ok(rows.into_iter().enumerate().map(|(at, r)| RankingEntryRead {
        registration_id: r.id, athlete_id: r.athlete_id, name: r.name, club_name: r.club_name, score: r.score,
        place: r.score.map(|_| at + 1), absence: r.poomsae_absence.as_deref().map(Absence::stored),
    }).collect())
}
