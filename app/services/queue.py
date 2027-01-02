from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Area, Bracket, Match, MatchStatus, Tournament, TournamentStatus
from app.schemas.matches import ScheduledMatchRead
from app.services.access import area_of_tournament_or_422, lock_and_reread_or_404, require_status
from app.services.live_board import scheduled_match_reads

NOT_IN_PROGRESS = "La cola solo se mueve y se reordena con el torneo en curso"


def area_queue(db: Session, area_id: int) -> list[Match]:
    db.flush()
    return list(db.scalars(select(Match).where(Match.area_id == area_id).order_by(Match.queue_position, Match.id)))


def renumber_queues(db: Session, area_ids: set[int | None]) -> None:
    for area_id in area_ids - {None}:
        for position, match in enumerate(area_queue(db, area_id), start=1):
            match.queue_position = position


def area_loads(db: Session, areas: list[Area]) -> dict[int, int]:
    db.flush()
    loads = {area.id: 0 for area in areas}
    rows = db.execute(
        select(Match.area_id, func.count())
        .where(Match.area_id.in_(loads), Match.status == MatchStatus.PENDING, ~Match.round_scores.any())
        .group_by(Match.area_id)
    )
    loads.update(dict(rows.all()))
    return loads


def least_loaded(loads: dict[int, int]) -> int:
    return min(loads, key=lambda area_id: (loads[area_id], area_id))


def append_to_queue(db: Session, matches: list[Match], area: Area) -> None:
    old_area_ids = {match.area_id for match in matches}
    for match in matches:
        match.area_id = None
        match.queue_position = None
    renumber_queues(db, old_area_ids)
    last = max((match.queue_position for match in area_queue(db, area.id)), default=0)
    for position, match in enumerate(matches, start=last + 1):
        match.area_id = area.id
        match.queue_position = position


def _least_loaded_area(db: Session, tournament: Tournament) -> Area:
    return db.get(Area, least_loaded(area_loads(db, tournament.areas)))


def _insert_before(db: Session, match: Match, next_match: Match) -> None:
    position = next_match.queue_position
    for behind in area_queue(db, next_match.area_id):
        if behind.queue_position >= position:
            behind.queue_position += 1
    match.area_id = next_match.area_id
    match.queue_position = position


def return_to_queue(db: Session, match: Match, next_match: Match | None) -> None:
    if next_match is not None and next_match.area_id is not None:
        _insert_before(db, match, next_match)
        return
    bracket = match.bracket
    category_area_id = bracket.category.area_id if bracket.category else None
    area = db.get(Area, category_area_id) if category_area_id is not None else _least_loaded_area(db, bracket.tournament)
    append_to_queue(db, [match], area)


def distribute_matches(db: Session, tournament: Tournament) -> None:
    db.flush()
    rows = db.execute(
        select(Match, Bracket.category_id)
        .join(Bracket, Match.bracket_id == Bracket.id)
        .where(
            Bracket.tournament_id == tournament.id,
            Bracket.category_id.is_not(None),
            Match.status == MatchStatus.PENDING,
        )
    ).all()
    by_category: dict[int, list[Match]] = {}
    for match, category_id in rows:
        by_category.setdefault(category_id, []).append(match)
    categories = {category.id: category for category in tournament.categories}

    loads = {area.id: 0 for area in tournament.areas}
    for category_id, matches in by_category.items():
        if categories[category_id].area_id is not None:
            loads[categories[category_id].area_id] += len(matches)
    unassigned = [category_id for category_id in by_category if categories[category_id].area_id is None]
    for category_id in sorted(unassigned, key=lambda category_id: (-len(by_category[category_id]), category_id)):
        area_id = least_loaded(loads)
        categories[category_id].area_id = area_id
        loads[area_id] += len(by_category[category_id])

    entries = sorted(
        ((match, category_id) for category_id, matches in by_category.items() for match in matches),
        key=lambda entry: (entry[0].round_number, entry[1], entry[0].slot),
    )
    next_position: dict[int, int] = {}
    for match, category_id in entries:
        match.area_id = categories[category_id].area_id
        next_position[match.area_id] = next_position.get(match.area_id, 0) + 1
        match.queue_position = next_position[match.area_id]


def enqueue_exhibition(db: Session, bracket: Bracket, area: Area | None) -> None:
    matches = list(
        db.scalars(
            select(Match)
            .where(Match.bracket_id == bracket.id, Match.status == MatchStatus.PENDING)
            .order_by(Match.round_number, Match.slot)
        )
    )
    append_to_queue(db, matches, area or _least_loaded_area(db, bracket.tournament))


def move_match(db: Session, match_id: int, area_id: int) -> Match:
    match, tournament = lock_and_reread_or_404(db, Match, match_id)
    require_status(tournament, TournamentStatus.IN_PROGRESS, NOT_IN_PROGRESS)
    area = area_of_tournament_or_422(db, tournament, area_id)
    if match.area_id is None or not match.not_started:
        raise HTTPException(409, "Solo se puede mover un combate pendiente de la cola, sin rounds cargados")
    append_to_queue(db, [match], area)
    return match


def reorder_queue(db: Session, area_id: int, match_ids: list[int]) -> None:
    area, tournament = lock_and_reread_or_404(db, Area, area_id)
    require_status(tournament, TournamentStatus.IN_PROGRESS, NOT_IN_PROGRESS)
    pending = [match for match in area_queue(db, area.id) if match.not_started]
    if sorted(match_ids) != sorted(match.id for match in pending):
        raise HTTPException(422, "`match_ids` tiene que ser exactamente los combates pendientes del área, sin rounds")
    by_id = {match.id: match for match in pending}
    for position, match_id in zip(sorted(match.queue_position for match in pending), match_ids):
        by_id[match_id].queue_position = position


def read_queue(db: Session, area_id: int) -> list[ScheduledMatchRead]:
    matches = area_queue(db, area_id)
    return scheduled_match_reads(db, matches[0].bracket.tournament, matches) if matches else []
