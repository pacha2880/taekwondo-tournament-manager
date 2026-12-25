import type { Client } from "pg";
import type { Bracket, Fight, Motive, Outcome } from "./reglas";
import { winnerOf } from "./reglas";

type Row = {
  id: number; round_number: number; slot: number; athlete_red_id: number | null; athlete_blue_id: number | null; winner_id: number | null;
  forfeited_athlete_id: number | null; status: string; win_method: string | null; size: number; rounds_to_win: number; red: number[]; blue: number[];
};

function outcomeOf(row: Row): Outcome {
  const { winner_id: winner, forfeited_athlete_id: gone } = row;
  const motive: Motive = row.win_method === "DISQUALIFICATION" ? "disqualification" : "withdrawal";
  if (row.status === "PENDING") return { kind: "pending" };
  if (row.status === "NO_CONTEST") return { kind: "no_contest" };
  if (winner === null) throw new Error(`combate ${row.id} imposible: ${row.status} sin ganador`);
  if (row.status === "BYE") return { kind: "bye", winner };
  if (row.status === "FINISHED") return gone === null ? { kind: "fought", winner } : { kind: "abandoned", winner, gone, motive };
  if (row.status === "WALKOVER") return gone === null ? { kind: "automatic", winner } : { kind: "withdrawn", winner, gone, motive };
  throw new Error(`combate ${row.id} imposible: ${row.status}`);
}

function columnsOf(outcome: Outcome): [status: string, method: string | null] {
  switch (outcome.kind) {
    case "pending": return ["PENDING", null];
    case "no_contest": return ["NO_CONTEST", null];
    case "bye": return ["BYE", null];
    case "fought": return ["FINISHED", "POINTS"];
    case "abandoned": return ["FINISHED", outcome.motive.toUpperCase()];
    case "withdrawn": return ["WALKOVER", outcome.motive.toUpperCase()];
    case "automatic": return ["WALKOVER", null];
  }
}

export async function lockedTournamentStatus(db: Client, matchId: number): Promise<string | undefined> {
  const { rows } = await db.query<{ status: string }>(
    `select status::text from tournaments where id=(select b.tournament_id from matches m join brackets b on b.id=m.bracket_id where m.id=$1) for update`, [matchId]);
  return rows[0]?.status;
}

export async function lockedBracketOf(db: Client, matchId: number): Promise<Bracket> {
  const { rows } = await db.query<Row>(
    `select m.id, m.round_number, m.slot, m.athlete_red_id, m.athlete_blue_id, m.winner_id, m.forfeited_athlete_id, m.status::text, m.win_method::text,
            b.size, coalesce(c.rounds_to_win, 2) as rounds_to_win,
            array(select r.red_points from round_scores r where r.match_id=m.id order by r.round_number) as red,
            array(select r.blue_points from round_scores r where r.match_id=m.id order by r.round_number) as blue
       from matches m join brackets b on b.id=m.bracket_id left join categories c on c.id=b.category_id
      where m.bracket_id=(select bracket_id from matches where id=$1) order by m.round_number, m.slot for update of m`, [matchId]);
  const matches = rows.map((row): Fight => ({
    id: row.id, round: row.round_number, slot: row.slot, red: row.athlete_red_id, blue: row.athlete_blue_id,
    outcome: outcomeOf(row), rounds: row.red.map((red, i) => ({ red, blue: row.blue[i] })),
  }));
  return { size: rows[0].size, roundsToWin: rows[0].rounds_to_win, matches };
}

export async function insertRound(db: Client, matchId: number, number: number, red: number, blue: number, winner: number, by: string): Promise<number> {
  const { rows } = await db.query<{ id: number }>(
    `insert into round_scores (match_id, round_number, red_points, blue_points, round_winner_id, recorded_by) values ($1,$2,$3,$4,$5,$6) returning id`,
    [matchId, number, red, blue, winner, by]);
  return rows[0].id;
}

export async function saveChangedMatches(db: Client, before: Bracket, after: Bracket): Promise<void> {
  const now = new Date().toISOString().replace("Z", "");
  for (const [at, match] of after.matches.entries()) {
    const old = before.matches[at];
    if (old.red === match.red && old.blue === match.blue && old.outcome === match.outcome) continue;
    const [status, method] = columnsOf(match.outcome);
    await db.query(
      `update matches set athlete_red_id=$2, athlete_blue_id=$3, winner_id=$4, status=$5::matchstatus, win_method=$6::winmethod, finished_at=coalesce($7::timestamp, finished_at) where id=$1`,
      [match.id, match.red, match.blue, winnerOf(match.outcome), status, method, match.finishedNow ? now : null]);
  }
}
