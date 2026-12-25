use chrono::{DateTime, NaiveDateTime};
use reglas::{Bracket, Match, Motive, Outcome, Phase, Points};
use sqlx::PgConnection;

use crate::fault::Fault;

pub struct Stored { pub bracket: Bracket, pub ids: Vec<i32> }

fn moment(seconds: i64) -> NaiveDateTime { DateTime::from_timestamp_micros(seconds).unwrap().naive_utc() }

fn outcome(id: i32, status: &str, winner: Option<i32>, gone: Option<i32>, method: Option<&str>) -> Result<Outcome, Fault> {
    let motive = if method == Some("DISQUALIFICATION") { Motive::Disqualification } else { Motive::Withdrawal };
    Ok(match (status, winner, gone) {
        ("PENDING", None, None) => Outcome::Pending,
        ("NO_CONTEST", None, None) => Outcome::NoContest,
        ("BYE", Some(winner), None) => Outcome::Bye { winner },
        ("FINISHED", Some(winner), None) => Outcome::Fought { winner },
        ("FINISHED", Some(winner), Some(gone)) => Outcome::Abandoned { winner, gone, motive },
        ("WALKOVER", Some(winner), Some(gone)) => Outcome::Withdrawn { winner, gone, motive },
        ("WALKOVER", Some(winner), None) => Outcome::AutomaticWalkover { winner },
        impossible => return Err(Fault::Broken(format!("combate {id} imposible: {impossible:?}"))),
    })
}

fn columns(outcome: Outcome) -> (&'static str, Option<&'static str>) {
    let method = |motive| Some(match motive { Motive::Withdrawal => "WITHDRAWAL", Motive::Disqualification => "DISQUALIFICATION" });
    match outcome {
        Outcome::Pending => ("PENDING", None),
        Outcome::Bye { .. } => ("BYE", None),
        Outcome::NoContest => ("NO_CONTEST", None),
        Outcome::Fought { .. } => ("FINISHED", Some("POINTS")),
        Outcome::Abandoned { motive, .. } => ("FINISHED", method(motive)),
        Outcome::Withdrawn { motive, .. } => ("WALKOVER", method(motive)),
        Outcome::AutomaticWalkover { .. } => ("WALKOVER", None),
    }
}

pub async fn bracket_of(db: &mut PgConnection, match_id: i32) -> Result<Stored, Fault> {
    let rows = sqlx::query!(
        r#"select m.id, m.round_number, m.slot, m.athlete_red_id, m.athlete_blue_id, m.winner_id, m.forfeited_athlete_id, m.status::text as "status!",
                  m.phase::text as "phase!", m.red_inspected, m.blue_inspected, m.finished_at, m.win_method::text as win_method, b.size,
                  coalesce(c.rounds_to_win, 2) as "rounds_to_win!",
                  array(select r.red_points from round_scores r where r.match_id=m.id order by r.round_number) as "red!",
                  array(select r.blue_points from round_scores r where r.match_id=m.id order by r.round_number) as "blue!"
           from matches m join brackets b on b.id=m.bracket_id left join categories c on c.id=b.category_id
           where m.bracket_id=(select bracket_id from matches where id=$1) order by m.round_number, m.slot"#, match_id
    ).fetch_all(db).await?;
    let ids = rows.iter().map(|r| r.id).collect();
    let (size, rounds_to_win) = (rows[0].size as usize, rows[0].rounds_to_win as usize);
    let matches = rows.into_iter().map(|r| Ok(Match {
        round: r.round_number as u32, slot: r.slot as usize, red: r.athlete_red_id, blue: r.athlete_blue_id,
        outcome: outcome(r.id, &r.status, r.winner_id, r.forfeited_athlete_id, r.win_method.as_deref())?,
        rounds: r.red.iter().zip(&r.blue).map(|(&red, &blue)| Points { red, blue }).collect(),
        phase: match r.phase.as_str() { "CALLED" => Phase::Called, "READY" => Phase::Ready, _ => Phase::Pending },
        red_inspected: r.red_inspected, blue_inspected: r.blue_inspected, finished_at: r.finished_at.map(|t| t.and_utc().timestamp_micros()),
    })).collect::<Result<_, Fault>>()?;
    Ok(Stored { bracket: Bracket { size, rounds_to_win, matches }, ids })
}

pub async fn save_changed_matches(db: &mut PgConnection, ids: &[i32], before: &Bracket, after: &Bracket) -> Result<(), Fault> {
    for ((id, old), new) in ids.iter().zip(&before.matches).zip(&after.matches) {
        let without_rounds = |m: &Match| Match { rounds: vec![], ..m.clone() };
        if without_rounds(old) == without_rounds(new) { continue; }
        let (status, method) = columns(new.outcome);
        let phase = match new.phase { Phase::Pending => "PENDING", Phase::Called => "CALLED", Phase::Ready => "READY" };
        sqlx::query!(
            "update matches set athlete_red_id=$2, athlete_blue_id=$3, winner_id=$4, forfeited_athlete_id=$5, status=($6::text)::matchstatus,
                    win_method=($7::text)::winmethod, phase=($8::text)::matchphase, red_inspected=$9, blue_inspected=$10, finished_at=$11 where id=$1",
            id, new.red, new.blue, new.outcome.winner(), new.outcome.gone(), status, method, phase, new.red_inspected, new.blue_inspected, new.finished_at.map(moment)
        ).execute(&mut *db).await?;
    }
    Ok(())
}
