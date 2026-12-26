export type Motive = "withdrawal" | "disqualification";
export type Outcome =
  | { kind: "pending" } | { kind: "no_contest" }
  | { kind: "bye" | "fought" | "automatic"; winner: number }
  | { kind: "abandoned" | "withdrawn"; winner: number; gone: number; motive: Motive };
export type Points = { red: number; blue: number };
export type Fight = { id: number; round: number; slot: number; red: number | null; blue: number | null; outcome: Outcome; rounds: Points[]; finishedNow?: true };
export type Bracket = { size: number; roundsToWin: number; matches: Fight[] };
export type Rejection =
  | { why: "already_finished" } | { why: "not_fought" } | { why: "without_both_athletes" }
  | { why: "round_out_of_order"; expected: number; sent: number } | { why: "tied_round" };

export function winnerOf(outcome: Outcome): number | null {
  switch (outcome.kind) {
    case "bye": case "fought": case "automatic": case "abandoned": case "withdrawn": return outcome.winner;
    case "pending": case "no_contest": return null;
  }
}

function advance(bracket: Bracket, at: number): void {
  const match = bracket.matches[at], winner = winnerOf(match.outcome);
  const next = bracket.matches[at - match.slot + (bracket.size >> match.round) + (match.slot >> 1)];
  if (winner === null || !next) return;
  if (match.slot % 2 === 0) next.red = winner; else next.blue = winner;
}

function resolvePendingWalkovers(bracket: Bracket): void {
  for (let at = bracket.size / 2; at < bracket.matches.length; at++) {
    const match = bracket.matches[at], first = at - match.slot - (bracket.size >> (match.round - 1)) + 2 * match.slot;
    const origins = [bracket.matches[first].outcome, bracket.matches[first + 1].outcome];
    if (match.outcome.kind !== "pending" || origins.some((origin) => origin.kind === "pending")) continue;
    const winners = origins.map(winnerOf).filter((winner) => winner !== null);
    if (winners.length === 2) continue;
    match.outcome = winners.length ? { kind: "automatic", winner: winners[0] } : { kind: "no_contest" };
    advance(bracket, at);
  }
}

export function recordRound(bracket: Bracket, at: number, sent: number, points: Points): Rejection | { roundWinner: number } {
  const match = bracket.matches[at];
  switch (match.outcome.kind) {
    case "fought": case "abandoned": return { why: "already_finished" };
    case "bye": case "automatic": case "withdrawn": case "no_contest": return { why: "not_fought" };
    case "pending": break;
    default: match.outcome satisfies never;
  }
  if (match.red === null || match.blue === null) return { why: "without_both_athletes" };
  const expected = match.rounds.length + 1;
  if (sent !== expected) return { why: "round_out_of_order", expected, sent };
  if (points.red === points.blue) return { why: "tied_round" };
  match.rounds.push(points);
  const red = match.rounds.filter((round) => round.red > round.blue).length, blue = match.rounds.length - red;
  if (Math.max(red, blue) >= bracket.roundsToWin) {
    match.outcome = { kind: "fought", winner: red > blue ? match.red : match.blue };
    match.finishedNow = true;
    advance(bracket, at);
    resolvePendingWalkovers(bracket);
  }
  return { roundWinner: points.red > points.blue ? match.red : match.blue };
}
