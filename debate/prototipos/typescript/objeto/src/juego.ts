import { FOTO, ROLE } from "./consultas";
import { Fault, refused, unauthorized } from "./falla";
import { type Bracket, type Fight, type Motive, type Outcome, recordRound, winnerOf } from "./reglas";

type Row = {
  id: number; round: number; slot: number; red: number | null; blue: number | null; winner: number | null; gone: number | null;
  status: string; method: string | null; points: [number, number][];
};
type Snapshot = { tournament_id: number; tournament_status: string; size: number; rounds_to_win: number; matches: Row[] };
export type Round = { match_id: number; round_number: number; red_points: number; blue_points: number };

function outcomeOf(row: Row): Outcome {
  const { winner, gone } = row, motive: Motive = row.method === "DISQUALIFICATION" ? "disqualification" : "withdrawal";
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

export function one<T>(sql: SqlStorage, query: string, ...args: SqlStorageValue[]): T | undefined {
  const row = sql.exec<{ j: string }>(query, ...args).toArray()[0];
  return row && JSON.parse(row.j) as T;
}

export function record(storage: DurableObjectStorage, round: Round, by: string, team: boolean) {
  const { sql } = storage;
  if (team || by !== "admin") {
    const role = one<{ active: number; allowed: number }>(sql, ROLE, by);
    if (!role?.active) throw unauthorized();
    if (!role.allowed) throw new Fault(403, "No tienes permiso para esta acción");
  }
  const snapshot = one<Snapshot>(sql, FOTO, round.match_id);
  if (!snapshot) throw new Fault(404, "Combate no encontrado");
  if (snapshot.tournament_status !== "IN_PROGRESS") throw new Fault(409, "Solo se pueden cargar resultados con el torneo en curso");
  const matches = snapshot.matches.map((row): Fight => ({
    id: row.id, round: row.round, slot: row.slot, red: row.red, blue: row.blue, outcome: outcomeOf(row), rounds: row.points.map(([red, blue]) => ({ red, blue })),
  }));
  const bracket: Bracket = { size: snapshot.size, roundsToWin: snapshot.rounds_to_win, matches };
  const before = matches.map((match) => ({ ...match }));
  const result = recordRound(bracket, matches.findIndex((match) => match.id === round.match_id), round.round_number, { red: round.red_points, blue: round.blue_points });
  if ("why" in result) throw refused(result);
  const now = new Date().toISOString().replace("Z", "000Z");
  return storage.transactionSync(() => {
    const { id } = sql.exec<{ id: number }>(
      "insert into round_scores (match_id, round_number, red_points, blue_points, round_winner_id, recorded_by) values (?,?,?,?,?,?) returning id",
      round.match_id, round.round_number, round.red_points, round.blue_points, result.roundWinner, by).one();
    for (const [at, match] of matches.entries()) {
      const old = before[at];
      if (old.red === match.red && old.blue === match.blue && old.outcome === match.outcome) continue;
      const [status, method] = columnsOf(match.outcome);
      sql.exec("update matches set athlete_red_id=?, athlete_blue_id=?, winner_id=?, status=?, win_method=?, finished_at=coalesce(?, finished_at) where id=?",
        match.red, match.blue, winnerOf(match.outcome), status, method, match.finishedNow ? now : null, match.id);
    }
    sql.exec("update version_torneo set version=version+1 where tournament_id=?", snapshot.tournament_id);
    return { round_number: round.round_number, red_points: round.red_points, blue_points: round.blue_points, id, match_id: round.match_id, round_winner_id: result.roundWinner };
  });
}
