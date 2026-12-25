//! Leer una llave, decidir, y devolver las escrituras. Puro: ni red, ni base, ni reloj.
use reglas::{Bracket, Match, Motive, Outcome, Phase, Points, Rejection};
use serde::Deserialize;
use worker::{SqlStorageValue as V, wasm_bindgen::JsValue};

use crate::Fault;

pub const FOTO: &str = "select json_object('tournament_id', t.id, 'tournament_status', t.status, 'version', (select version from version_torneo where tournament_id=t.id),
 'size', b.size, 'rounds_to_win', coalesce(c.rounds_to_win, 2),
 'matches', (select json_group_array(json(j)) from (select json_object('id', m.id, 'round', m.round_number, 'slot', m.slot, 'red', m.athlete_red_id, 'blue', m.athlete_blue_id,
   'winner', m.winner_id, 'gone', m.forfeited_athlete_id, 'status', m.status, 'method', m.win_method, 'phase', m.phase, 'red_ok', m.red_inspected, 'blue_ok', m.blue_inspected, 'finished_at', m.finished_at,
   'points', (select json_group_array(json_array(red_points, blue_points)) from (select * from round_scores r where r.match_id=m.id order by r.round_number))) j
   from matches m where m.bracket_id=b.id order by m.round_number, m.slot))) as j
 from matches x join brackets b on b.id=x.bracket_id join tournaments t on t.id=b.tournament_id left join categories c on c.id=b.category_id where x.id=?";

#[derive(Deserialize)]
struct Row { id: i32, round: u32, slot: usize, red: Option<i32>, blue: Option<i32>, winner: Option<i32>, gone: Option<i32>, status: String, method: Option<String>, phase: String, red_ok: u8, blue_ok: u8, finished_at: Option<String>, points: Vec<(i32, i32)> }
#[derive(Deserialize)]
pub struct Snapshot { pub tournament_id: i32, tournament_status: String, pub version: i64, size: usize, rounds_to_win: usize, matches: Vec<Row> }

pub struct Write { pub sql: &'static str, pub with: Vec<V> }
pub struct Round { pub match_id: i32, pub number: i32, pub red: i32, pub blue: i32, pub by: String }

fn outcome(r: &Row) -> Result<Outcome, Fault> {
    let motive = if r.method.as_deref() == Some("DISQUALIFICATION") { Motive::Disqualification } else { Motive::Withdrawal };
    Ok(match (r.status.as_str(), r.winner, r.gone) {
        ("PENDING", None, None) => Outcome::Pending,
        ("NO_CONTEST", None, None) => Outcome::NoContest,
        ("BYE", Some(winner), None) => Outcome::Bye { winner },
        ("FINISHED", Some(winner), None) => Outcome::Fought { winner },
        ("FINISHED", Some(winner), Some(gone)) => Outcome::Abandoned { winner, gone, motive },
        ("WALKOVER", Some(winner), Some(gone)) => Outcome::Withdrawn { winner, gone, motive },
        ("WALKOVER", Some(winner), None) => Outcome::AutomaticWalkover { winner },
        _ => return Err(Fault::Broken(format!("combate {} imposible", r.id))),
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

pub fn text(why: Rejection) -> Fault {
    let (status, text) = match why {
        Rejection::AlreadyFinished => (409, "El combate ya está finalizado".into()),
        Rejection::NotFought => (409, "Este combate no se pelea (pase directo, ganado sin pelear o sin combate): no admite rounds".into()),
        Rejection::WithoutBothAthletes => (400, "El combate todavía no tiene ambos atletas definidos".into()),
        Rejection::RoundOutOfOrder { expected, sent } => (409, format!("El round que sigue es el {expected}, no el {sent}; recargá el combate")),
        Rejection::TiedRound => (422, "Un round no puede terminar en empate".into()),
        other => return Fault::Broken(format!("{other:?}")),
    };
    Fault::Detail(status, text)
}

/// El `now` viaja como marca en segundos solo para saber qué combate terminó ahora; el texto exacto lo pone quien llama.
pub fn record_round(foto: &str, round: &Round, now: &str) -> Result<(Snapshot, Vec<Write>, Option<i32>), Fault> {
    let foto: Snapshot = serde_json::from_str(foto).map_err(|e| Fault::Broken(e.to_string()))?;
    if foto.tournament_status != "IN_PROGRESS" { return Err(Fault::Detail(409, "Solo se pueden cargar resultados con el torneo en curso".into())); }
    let matches = foto.matches.iter().map(|r| Ok(Match {
        round: r.round, slot: r.slot, red: r.red, blue: r.blue, outcome: outcome(r)?, rounds: r.points.iter().map(|&(red, blue)| Points { red, blue }).collect(),
        phase: match r.phase.as_str() { "CALLED" => Phase::Called, "READY" => Phase::Ready, _ => Phase::Pending }, red_inspected: r.red_ok == 1, blue_inspected: r.blue_ok == 1,
        finished_at: r.finished_at.as_ref().map(|_| 0),
    })).collect::<Result<_, Fault>>()?;
    let before = Bracket { size: foto.size, rounds_to_win: foto.rounds_to_win, matches };
    let mut after = before.clone();
    let at = foto.matches.iter().position(|m| m.id == round.match_id).ok_or_else(|| Fault::Broken("la llave no trae el combate".into()))?;
    let points = Points { red: round.red, blue: round.blue };
    after.record_round(at, round.number, points, 1).map_err(text)?;
    let winner = before.matches[at].round_winner(points);
    let mut writes = vec![Write {
        sql: "insert into round_scores (match_id, round_number, red_points, blue_points, round_winner_id, recorded_by) values (?,?,?,?,?,?) returning id",
        with: vec![round.match_id.into(), round.number.into(), round.red.into(), round.blue.into(), winner.into(), round.by.clone().into()],
    }];
    for ((row, old), new) in foto.matches.iter().zip(&before.matches).zip(&after.matches) {
        if (Match { rounds: vec![], ..old.clone() }) == (Match { rounds: vec![], ..new.clone() }) { continue; }
        let (status, method) = columns(new.outcome);
        let phase = match new.phase { Phase::Pending => "PENDING", Phase::Called => "CALLED", Phase::Ready => "READY" };
        let finished = if new.finished_at == Some(1) { Some(now.to_owned()) } else { row.finished_at.clone() };
        writes.push(Write {
            sql: "update matches set athlete_red_id=?, athlete_blue_id=?, winner_id=?, forfeited_athlete_id=?, status=?, win_method=?, phase=?, red_inspected=?, blue_inspected=?, finished_at=? where id=?",
            with: vec![new.red.into(), new.blue.into(), new.outcome.winner().into(), new.outcome.gone().into(), status.into(), method.into(), phase.into(),
                (new.red_inspected as i32).into(), (new.blue_inspected as i32).into(), finished.into(), row.id.into()],
        });
    }
    writes.push(Write { sql: "update version_torneo set version=version+1 where tournament_id=?", with: vec![foto.tournament_id.into()] });
    Ok((foto, writes, winner))
}

pub fn js(values: &[V]) -> Vec<JsValue> { values.iter().cloned().map(JsValue::from).collect() }
