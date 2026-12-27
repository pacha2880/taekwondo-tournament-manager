import { record } from "./juego";

type Pending = { id: number; next: number };

export function playEverything(storage: DurableObjectStorage, tournament: number) {
  const seen: string[] = [];
  for (let turn = 0; ; turn++) {
    const ready = storage.sql.exec<Pending>(`select m.id, 1 + (select count(*) from round_scores r where r.match_id = m.id) as next from matches m join brackets b on b.id = m.bracket_id
      where b.tournament_id = ? and m.status = 'PENDING' and m.athlete_red_id is not null and m.athlete_blue_id is not null order by m.id`, tournament).toArray();
    if (!ready.length) return { turns: turn, seen };
    const { id, next } = ready[turn % ready.length], red_points = (id * 7 + turn * 5) % 13, blue_points = (id * 3 + turn * 11) % 12;
    try { seen.push(JSON.stringify(record(storage, { match_id: id, round_number: next, red_points, blue_points }, "admin", false))); }
    catch (error) { seen.push(String((error as { detail?: unknown }).detail)); if (turn > 5000) throw error; }
  }
}

export function rows(storage: DurableObjectStorage) {
  return ["matches", "round_scores"].map((name) => storage.sql.exec(`select * from ${name} order by id`).toArray().map(({ finished_at, ...row }) => ({ ...row, ended: finished_at !== null })));
}
