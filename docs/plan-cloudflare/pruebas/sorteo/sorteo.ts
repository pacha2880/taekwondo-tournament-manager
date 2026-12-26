export type Participant = { athlete: number; club: number; disqualified: boolean };
export type Dice = { below(limit: number): number; unit(): number };

function shuffle<T>(items: T[], dice: Dice): void {
  for (let at = items.length - 1; at > 0; at--) {
    const other = dice.below(at + 1);
    [items[at], items[other]] = [items[other], items[at]];
  }
}

function twoDifferent<T>(items: T[], dice: Dice): [T, T] {
  const count = items.length;
  if (count <= 21) {
    const pool = [...items];
    const first = dice.below(count);
    const chosen = pool[first];
    pool[first] = pool[count - 1];
    return [chosen, pool[dice.below(count - 1)]];
  }
  const first = dice.below(count);
  let second = dice.below(count);
  while (second === first) second = dice.below(count);
  return [items[first], items[second]];
}

export function seedingOrder(size: number): number[] {
  return size === 1 ? [1] : seedingOrder(size / 2).flatMap((seed) => [seed, size + 1 - seed]);
}

function takeFromLargestClubs(pool: Participant[], count: number, dice: Dice): Participant[] {
  const byClub = new Map<number, Participant[]>();
  for (const one of pool) byClub.set(one.club, [...(byClub.get(one.club) ?? []), one]);
  return Array.from({ length: count }, () => {
    const biggest = Math.max(...[...byClub.values()].map((members) => members.length));
    const clubs = [...byClub].filter(([, members]) => members.length === biggest).map(([club]) => club);
    const club = clubs[dice.below(clubs.length)];
    const members = byClub.get(club)!;
    const taken = members.pop()!;
    if (members.length === 0) byClub.delete(club);
    return taken;
  });
}

function pairAvoidingSameClub(enabled: Participant[], dice: Dice): Participant[][] {
  const pool = [...enabled];
  shuffle(pool, dice);
  const size = new Map<number, number>();
  for (const one of pool) size.set(one.club, (size.get(one.club) ?? 0) + 1);
  const tiebreak = new Map([...size.keys()].map((club) => [club, dice.unit()]));
  pool.sort((a, b) => size.get(b.club)! - size.get(a.club)! || tiebreak.get(a.club)! - tiebreak.get(b.club)!);
  const half = Math.floor(pool.length / 2);
  const pairs = pool.slice(0, half).map((one, at) => [one, pool[half + at]]);
  const clash = (pair: Participant[]) => Number(pair[0].club === pair[1].club);
  for (let turn = 0; turn < pairs.length * 4 && pairs.length >= 2; turn++) {
    const [first, second] = twoDifferent(pairs, dice);
    const a = dice.below(2), b = dice.below(2);
    const before = clash(first) + clash(second);
    [first[a], second[b]] = [second[b], first[a]];
    if (clash(first) + clash(second) > before) [first[a], second[b]] = [second[b], first[a]];
  }
  return pairs;
}

export function drawFirstRound(participants: Participant[], dice: Dice): (number | null)[] {
  let size = 1;
  while (size < participants.length) size *= 2;
  const byes = size - participants.length;
  let enabled = participants.filter((one) => !one.disqualified);
  let disqualified = participants.filter((one) => one.disqualified);
  shuffle(enabled, dice);
  shuffle(disqualified, dice);
  const withBye = takeFromLargestClubs(enabled, Math.min(byes, enabled.length), dice);
  withBye.push(...disqualified.slice(0, byes - withBye.length));
  disqualified = disqualified.filter((one) => !withBye.includes(one));
  enabled = enabled.filter((one) => !withBye.includes(one));
  const against = takeFromLargestClubs(enabled, Math.min(enabled.length, disqualified.length), dice);
  enabled = enabled.filter((one) => !against.includes(one));
  const pairs = against.map((one, at) => [one, disqualified[at]]);
  pairs.push(...pairAvoidingSameClub(enabled, dice));
  const leftover = disqualified.slice(against.length);
  for (let at = 0; at + 1 < leftover.length; at += 2) pairs.push([leftover[at], leftover[at + 1]]);
  const seeds = seedingOrder(size);
  const positions = Array.from({ length: size / 2 }, (_, at) => at);
  const isBye = (at: number) => Math.max(seeds[2 * at], seeds[2 * at + 1]) > participants.length;
  shuffle(withBye, dice);
  shuffle(pairs, dice);
  const slots: (Participant | null)[][] = [];
  const realPositions = positions.filter((at) => !isBye(at));
  positions.filter(isBye).forEach((at, order) => { if (withBye[order]) slots[at] = [withBye[order], null]; });
  pairs.slice(0, realPositions.length).forEach((pair, order) => { slots[realPositions[order]] = dice.unit() < 0.5 ? pair : [pair[1], pair[0]]; });
  return positions.flatMap((at) => slots[at].map((one) => one?.athlete ?? null));
}
