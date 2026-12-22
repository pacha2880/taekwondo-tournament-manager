import random
from collections import Counter
from typing import NamedTuple

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import FINAL_MATCH_STATUSES, Athlete, Bracket, Category, Match, MatchStatus, Registration, Tournament
from app.schemas.matches import BracketRead, MatchRead
from app.services.weigh_in import DISQUALIFIED_STATUSES


class NotEnoughAthletes(Exception):
    pass


def next_power_of_two(n: int) -> int:
    power = 1
    while power < n:
        power *= 2
    return power


def seeding_order(size: int) -> list[int]:
    if size == 1:
        return [1]
    return [s for seed in seeding_order(size // 2) for s in (seed, size + 1 - seed)]


class Participant(NamedTuple):
    athlete_id: int
    club_id: int
    disqualified: bool


def _take_from_largest_clubs(pool: list[Participant], count: int, rng: random.Random) -> list[Participant]:
    by_club: dict[int, list[Participant]] = {}
    for participant in pool:
        by_club.setdefault(participant.club_id, []).append(participant)
    taken = []
    for _ in range(count):
        biggest = max(len(members) for members in by_club.values())
        club = rng.choice([c for c, members in by_club.items() if len(members) == biggest])
        taken.append(by_club[club].pop())
        if not by_club[club]:
            del by_club[club]
    return taken


def _pair_avoiding_same_club(pool: list[Participant], rng: random.Random) -> list[tuple[Participant, Participant]]:
    pool = list(pool)
    rng.shuffle(pool)
    club_size = Counter(p.club_id for p in pool)
    club_tiebreak = {club: rng.random() for club in club_size}
    pool.sort(key=lambda p: (-club_size[p.club_id], club_tiebreak[p.club_id]))
    half = len(pool) // 2
    pairs = [[a, b] for a, b in zip(pool[:half], pool[half:])]
    _shuffle_pairs_without_adding_clashes(pairs, rng)
    return [(a, b) for a, b in pairs]


def _shuffle_pairs_without_adding_clashes(pairs: list[list[Participant]], rng: random.Random) -> None:
    clashes = lambda pair: pair[0].club_id == pair[1].club_id  # noqa: E731
    for _ in range(len(pairs) * 4):
        if len(pairs) < 2:
            break
        first, second = rng.sample(pairs, 2)
        side_a, side_b = rng.randrange(2), rng.randrange(2)
        before = clashes(first) + clashes(second)
        first[side_a], second[side_b] = second[side_b], first[side_a]
        if clashes(first) + clashes(second) > before:
            first[side_a], second[side_b] = second[side_b], first[side_a]


def draw_first_round_slots(participants: list[Participant], rng: random.Random | None = None) -> list[int | None]:
    if len(participants) < 2:
        raise NotEnoughAthletes("Se necesitan al menos 2 atletas inscritos para generar una llave")
    rng = rng or random.Random()
    size = next_power_of_two(len(participants))
    bye_count = size - len(participants)

    enabled = [p for p in participants if not p.disqualified]
    disqualified = [p for p in participants if p.disqualified]
    rng.shuffle(enabled)
    rng.shuffle(disqualified)

    with_bye = _take_from_largest_clubs(enabled, min(bye_count, len(enabled)), rng)
    with_bye += disqualified[: bye_count - len(with_bye)]
    disqualified = [p for p in disqualified if p not in with_bye]
    enabled = [p for p in enabled if p not in with_bye]

    against_disqualified = _take_from_largest_clubs(enabled, min(len(enabled), len(disqualified)), rng)
    enabled = [p for p in enabled if p not in against_disqualified]
    pairs = list(zip(against_disqualified, disqualified))
    pairs += _pair_avoiding_same_club(enabled, rng)
    leftover = disqualified[len(against_disqualified) :]
    pairs += list(zip(leftover[::2], leftover[1::2]))

    seeds = seeding_order(size)
    athlete_count = len(participants)
    bye_positions = [i for i in range(size // 2) if max(seeds[2 * i], seeds[2 * i + 1]) > athlete_count]
    real_positions = [i for i in range(size // 2) if i not in bye_positions]
    rng.shuffle(with_bye)
    rng.shuffle(pairs)
    matches = {position: (participant, None) for position, participant in zip(bye_positions, with_bye)}
    for position, pair in zip(real_positions, pairs):
        matches[position] = pair if rng.random() < 0.5 else pair[::-1]
    return [p.athlete_id if p else None for i in range(size // 2) for p in matches[i]]


def resolve_athlete_names(db: Session, matches: list[Match]) -> dict[int, str]:
    athlete_ids = {
        athlete_id
        for match in matches
        for athlete_id in (match.athlete_red_id, match.athlete_blue_id, match.winner_id)
        if athlete_id is not None
    }
    if not athlete_ids:
        return {}
    return {a.id: a.name for a in db.scalars(select(Athlete).where(Athlete.id.in_(athlete_ids)))}


def next_match_of(db: Session, match: Match) -> Match | None:
    return db.get(Match, match.next_match_id) if match.next_match_id is not None else None


def place_in_next_match(db: Session, match: Match, athlete_id: int | None) -> None:
    next_match = next_match_of(db, match)
    if next_match is None:
        return
    even_slot_goes_to_red = match.slot % 2 == 0
    if even_slot_goes_to_red:
        next_match.athlete_red_id = athlete_id
    else:
        next_match.athlete_blue_id = athlete_id


def advance_winner(db: Session, match: Match) -> None:
    if match.winner_id is not None:
        place_in_next_match(db, match, match.winner_id)


def resolve_pending_walkovers(db: Session, bracket_id: int) -> None:
    db.flush()
    matches = db.scalars(select(Match).where(Match.bracket_id == bracket_id).order_by(Match.round_number)).all()
    sources: dict[int, list[Match]] = {}
    for match in matches:
        if match.next_match_id is not None:
            sources.setdefault(match.next_match_id, []).append(match)
    for match in matches:
        origins = sources.get(match.id, [])
        if match.status != MatchStatus.PENDING or not origins:
            continue
        if any(origin.status not in FINAL_MATCH_STATUSES for origin in origins):
            continue
        winners = [origin.winner_id for origin in origins if origin.winner_id is not None]
        if len(winners) == 2:
            continue
        match.status = MatchStatus.WALKOVER if winners else MatchStatus.NO_CONTEST
        match.winner_id = winners[0] if winners else None
        advance_winner(db, match)


def disqualified_athlete_ids(db: Session, category_id: int) -> set[int]:
    return set(
        db.scalars(
            select(Registration.athlete_id).where(
                Registration.category_id == category_id, Registration.weigh_in_status.in_(DISQUALIFIED_STATUSES)
            )
        )
    )


def fill_athlete_details(db: Session, category_id: int | None, match_reads: list) -> None:
    names = resolve_athlete_names(db, match_reads)
    exhibition_has_only_champions = category_id is None
    disqualified = set() if exhibition_has_only_champions else disqualified_athlete_ids(db, category_id)
    for match_read in match_reads:
        match_read.athlete_red_name = names.get(match_read.athlete_red_id)
        match_read.athlete_blue_name = names.get(match_read.athlete_blue_id)
        match_read.winner_name = names.get(match_read.winner_id)
        match_read.athlete_red_disqualified = match_read.athlete_red_id in disqualified
        match_read.athlete_blue_disqualified = match_read.athlete_blue_id in disqualified


def read_match(db: Session, match: Match) -> MatchRead:
    read = MatchRead.model_validate(match)
    fill_athlete_details(db, match.bracket.category_id, [read])
    return read


def read_bracket(db: Session, bracket: Bracket) -> BracketRead:
    read = BracketRead.model_validate(bracket)
    fill_athlete_details(db, bracket.category_id, read.matches)
    return read


def bracket_of_category_or_404(db: Session, category_id: int) -> Bracket:
    bracket = db.scalar(select(Bracket).where(Bracket.category_id == category_id))
    if bracket is None:
        raise HTTPException(404, "Esta categoría todavía no tiene una llave")
    return bracket


def generate_bracket(db: Session, category: Category, rng: random.Random | None = None) -> Bracket:
    participants = [
        Participant(athlete_id, club_id, status in DISQUALIFIED_STATUSES)
        for athlete_id, club_id, status in db.execute(
            select(Registration.athlete_id, Athlete.club_id, Registration.weigh_in_status)
            .join(Athlete, Registration.athlete_id == Athlete.id)
            .where(Registration.category_id == category.id)
        )
    ]
    return _build_bracket(db, participants, rng, tournament_id=category.tournament_id, category_id=category.id)


def generate_exhibition_bracket(
    db: Session, tournament: Tournament, athlete_ids: list[int], name: str | None, rng: random.Random | None = None
) -> Bracket:
    participants = [
        Participant(athlete_id, club_id, False)
        for athlete_id, club_id in db.execute(select(Athlete.id, Athlete.club_id).where(Athlete.id.in_(athlete_ids)))
    ]
    if not name:
        taken = {bracket.name for bracket in tournament.exhibition_brackets}
        number = len(taken) + 1
        while f"Exhibición {number}" in taken:
            number += 1
        name = f"Exhibición {number}"
    return _build_bracket(db, participants, rng, tournament_id=tournament.id, name=name)


def _build_bracket(db: Session, participants: list[Participant], rng: random.Random | None, **owner) -> Bracket:
    first_round_slots = draw_first_round_slots(participants, rng=rng)
    disqualified = {p.athlete_id for p in participants if p.disqualified}
    size = len(first_round_slots)
    num_rounds = size.bit_length() - 1

    bracket = Bracket(size=size, **owner)
    db.add(bracket)
    db.flush()

    rounds = [
        [Match(bracket_id=bracket.id, round_number=r, slot=slot, status=MatchStatus.PENDING) for slot in range(size // 2**r)]
        for r in range(1, num_rounds + 1)
    ]
    for round_matches in rounds:
        db.add_all(round_matches)
    db.flush()

    for current_round, next_round in zip(rounds, rounds[1:]):
        for slot, match in enumerate(current_round):
            match.next_match_id = next_round[slot // 2].id

    for slot, match in enumerate(rounds[0]):
        red, blue = first_round_slots[2 * slot], first_round_slots[2 * slot + 1]
        match.athlete_red_id, match.athlete_blue_id = red, blue
        sides = [side for side in (red, blue) if side is not None]
        fighters = [side for side in sides if side not in disqualified]
        if len(sides) == 1 and fighters:
            match.status = MatchStatus.BYE
        elif len(fighters) == 1:
            match.status = MatchStatus.WALKOVER
        elif len(fighters) == 0:
            match.status = MatchStatus.NO_CONTEST
        if fighters and len(fighters) < 2:
            match.winner_id = fighters[0]
            advance_winner(db, match)

    resolve_pending_walkovers(db, bracket.id)
    return bracket
