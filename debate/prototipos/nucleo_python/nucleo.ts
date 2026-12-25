export type Outcome =
  | { kind: "pending" } | { kind: "no_contest" }
  | { kind: "bye" | "fought" | "automatic"; winner: number }
  | { kind: "abandoned" | "withdrawn"; winner: number; gone: number; motive: string };
export type Fight = { round: number; slot: number; red: number | null; blue: number | null; outcome: Outcome; rounds: [number, number][] };
export type Tree = { size: number; roundsToWin: number; matches: Fight[] };

export function winnerOf(o: Outcome): number | null {
  switch (o.kind) {
    case "bye": case "fought": case "automatic": case "abandoned": case "withdrawn": return o.winner;
    case "pending": case "no_contest": return null;
  }
}
function advance(t: Tree, at: number): void {
  const m = t.matches[at], winner = winnerOf(m.outcome), next = t.matches[at - m.slot + (t.size >> m.round) + (m.slot >> 1)];
  if (winner === null || !next) return;
  if (m.slot % 2 === 0) next.red = winner; else next.blue = winner;
}
export function resolvePendingWalkovers(t: Tree): void {
  for (let at = t.size / 2; at < t.matches.length; at++) {
    const m = t.matches[at], first = at - m.slot - (t.size >> (m.round - 1)) + 2 * m.slot;
    const origins = [t.matches[first].outcome, t.matches[first + 1].outcome];
    if (m.outcome.kind !== "pending" || origins.some((o) => o.kind === "pending")) continue;
    const winners = origins.map(winnerOf).filter((w) => w !== null);
    if (winners.length === 2) continue;
    m.outcome = winners.length ? { kind: "automatic", winner: winners[0] } : { kind: "no_contest" };
    advance(t, at);
  }
}
export function recordRound(t: Tree, at: number, number: number, points: [number, number]): string | null {
  const m = t.matches[at];
  if (m.outcome.kind === "fought" || m.outcome.kind === "abandoned") return "AlreadyFinished";
  if (m.outcome.kind !== "pending") return "NotFought";
  if (m.red === null || m.blue === null) return "WithoutBothAthletes";
  if (number !== m.rounds.length + 1) return `RoundOutOfOrder { expected: ${m.rounds.length + 1}, sent: ${number} }`;
  if (points[0] === points[1]) return "TiedRound";
  m.rounds.push(points);
  const red = m.rounds.filter(([r, b]) => r > b).length, blue = m.rounds.length - red;
  if (Math.max(red, blue) >= t.roundsToWin) {
    m.outcome = { kind: "fought", winner: red > blue ? m.red : m.blue };
    advance(t, at); resolvePendingWalkovers(t);
  }
  return null;
}
export function forfeit(t: Tree, at: number, gone: number, motive: string): string | null {
  const m = t.matches[at];
  if (m.outcome.kind !== "pending") return "ForfeitNotPending";
  if (m.red === null || m.blue === null) return "WithoutBothAthletes";
  if (gone !== m.red && gone !== m.blue) return "NotASide";
  m.outcome = { kind: m.rounds.length ? "abandoned" : "withdrawn", winner: gone === m.red ? m.blue : m.red, gone, motive };
  advance(t, at); resolvePendingWalkovers(t);
  return null;
}
