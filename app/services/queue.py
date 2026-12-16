from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Area, Bracket, Category, Match, MatchStatus, Tournament
from app.schemas import ScheduledMatchRead
from app.services.live_board import scheduled_match_reads

DEFAULT_AREAS = [("Área 1", "#1E88E5"), ("Área 2", "#43A047")]


def add_default_areas(tournament: Tournament) -> None:
    tournament.areas = [Area(name=name, color=color) for name, color in DEFAULT_AREAS]


def is_pending(match: Match) -> bool:
    return match.status == MatchStatus.PENDING and not match.round_scores


def is_in_combat(match: Match) -> bool:
    return match.status == MatchStatus.PENDING and bool(match.round_scores)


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


def _least_loaded(loads: dict[int, int]) -> int:
    return min(loads, key=lambda area_id: (loads[area_id], area_id))


def _append_to_queue(db: Session, matches: list[Match], area: Area) -> None:
    old_area_ids = {match.area_id for match in matches}
    for match in matches:
        match.area_id = None
        match.queue_position = None
    renumber_queues(db, old_area_ids)
    last = max((match.queue_position for match in area_queue(db, area.id)), default=0)
    for position, match in enumerate(matches, start=last + 1):
        match.area_id = area.id
        match.queue_position = position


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
        area_id = _least_loaded(loads)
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
    if area is None:
        tournament = bracket.tournament
        area = db.get(Area, _least_loaded(area_loads(db, tournament.areas)))
    _append_to_queue(db, matches, area)


def assign_category_areas(db: Session, categories: list[Category], area: Area | None) -> list[Category]:
    area_id = area.id if area else None
    changed = [category for category in categories if category.area_id != area_id]
    for category in changed:
        category.area_id = area_id
    if area is not None and changed:
        db.flush()
        to_move = list(
            db.scalars(
                select(Match)
                .join(Bracket, Match.bracket_id == Bracket.id)
                .where(
                    Bracket.category_id.in_([category.id for category in changed]),
                    Match.status == MatchStatus.PENDING,
                    ~Match.round_scores.any(),
                    Match.area_id.is_not(None),
                    Match.area_id != area.id,
                )
                .order_by(Match.area_id, Match.queue_position)
            )
        )
        if to_move:
            _append_to_queue(db, to_move, area)
    return changed


def move_match(db: Session, match: Match, area: Area) -> None:
    if match.area_id is None or not is_pending(match):
        raise HTTPException(status_code=409, detail="Solo se puede mover un combate pendiente de la cola, sin rounds cargados")
    _append_to_queue(db, [match], area)


def reorder_queue(db: Session, area: Area, match_ids: list[int]) -> None:
    db.get(Area, area.id, populate_existing=True, with_for_update=True)
    pending = [match for match in area_queue(db, area.id) if is_pending(match)]
    if sorted(match_ids) != sorted(match.id for match in pending):
        raise HTTPException(
            status_code=422, detail="`match_ids` tiene que ser exactamente los combates pendientes del área, sin rounds"
        )
    by_id = {match.id: match for match in pending}
    for position, match_id in zip(sorted(match.queue_position for match in pending), match_ids):
        by_id[match_id].queue_position = position


def _forget_collections_read_before_moving_so_the_delete_does_not_touch_them(db: Session, area: Area) -> None:
    db.expire(area)


def delete_area(db: Session, area: Area) -> None:
    others = [other for other in area.tournament.areas if other.id != area.id]
    if not others:
        raise HTTPException(status_code=409, detail="No se puede borrar la única área del torneo")
    queue = area_queue(db, area.id)
    if any(is_in_combat(match) for match in queue):
        raise HTTPException(status_code=409, detail="El área tiene un combate en curso: no se puede borrar")
    for category in area.categories:
        category.area_id = None
    loads = area_loads(db, others)
    areas = {other.id: other for other in others}
    by_bracket: dict[int, list[Match]] = {}
    for match in queue:
        if is_pending(match):
            by_bracket.setdefault(match.bracket_id, []).append(match)
        else:
            match.area_id = None
            match.queue_position = None
    for bracket_id, matches in by_bracket.items():
        target_id = _least_loaded(loads)
        loads[target_id] += len(matches)
        category_id = db.get(Bracket, bracket_id).category_id
        if category_id is not None:
            db.get(Category, category_id).area_id = target_id
        _append_to_queue(db, matches, areas[target_id])
    db.flush()
    _forget_collections_read_before_moving_so_the_delete_does_not_touch_them(db, area)
    db.delete(area)


def read_queue(db: Session, matches: list[Match]) -> list[ScheduledMatchRead]:
    if not matches:
        return []
    return scheduled_match_reads(db, matches[0].bracket.tournament, matches)
