from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AgeDivision, Area, Bracket, Category, Match, MatchStatus, Tournament
from app.schemas.areas import AreaCreate, AreaUpdate, CategoryAreaAssignment
from app.services.access import area_of_tournament_or_422, lock_and_reread_or_404, lock_tournament_or_404, sent_changes
from app.services.queue import append_to_queue, area_loads, area_queue, least_loaded
from app.services.text_search import normalized_name

DEFAULT_AREAS = [("Área 1", "#1E88E5"), ("Área 2", "#43A047")]


def add_default_areas(tournament: Tournament) -> None:
    tournament.areas = [Area(name=name, color=color) for name, color in DEFAULT_AREAS]


def _require_free_name(db: Session, tournament_id: int, name: str, own_id: int | None = None) -> None:
    other_names = db.scalars(select(Area.name).where(Area.tournament_id == tournament_id, Area.id != own_id))
    if any(normalized_name(other) == normalized_name(name) for other in other_names):
        raise HTTPException(409, "Ya hay un área con ese nombre en el torneo")


def create_area(db: Session, tournament_id: int, payload: AreaCreate) -> Area:
    tournament = lock_tournament_or_404(db, tournament_id)
    _require_free_name(db, tournament.id, payload.name)
    area = Area(tournament_id=tournament.id, **payload.model_dump())
    db.add(area)
    return area


def update_area(db: Session, area_id: int, payload: AreaUpdate) -> Area:
    area, _ = lock_and_reread_or_404(db, Area, area_id)
    changes = sent_changes(payload)
    if changes.get("name", area.name) != area.name:
        _require_free_name(db, area.tournament_id, changes["name"], own_id=area.id)
    for field, value in changes.items():
        setattr(area, field, value)
    return area


def _forget_collections_read_before_moving_so_the_delete_does_not_touch_them(db: Session, area: Area) -> None:
    db.expire(area)


def delete_area(db: Session, area_id: int) -> None:
    area, _ = lock_and_reread_or_404(db, Area, area_id)
    others = [other for other in area.tournament.areas if other.id != area.id]
    if not others:
        raise HTTPException(409, "No se puede borrar la única área del torneo")
    queue = area_queue(db, area.id)
    if any(match.in_combat for match in queue):
        raise HTTPException(409, "El área tiene un combate en curso: no se puede borrar")
    for category in area.categories:
        category.area_id = None
    loads = area_loads(db, others)
    areas = {other.id: other for other in others}
    by_bracket: dict[int, list[Match]] = {}
    for match in queue:
        if match.not_started:
            by_bracket.setdefault(match.bracket_id, []).append(match)
        else:
            match.area_id = None
            match.queue_position = None
    for bracket_id, matches in by_bracket.items():
        target_id = least_loaded(loads)
        loads[target_id] += len(matches)
        category_id = db.get(Bracket, bracket_id).category_id
        if category_id is not None and db.get(Category, category_id).area_id is None:
            db.get(Category, category_id).area_id = target_id
        append_to_queue(db, matches, areas[target_id])
    db.flush()
    _forget_collections_read_before_moving_so_the_delete_does_not_touch_them(db, area)
    db.delete(area)


def assign_area_to_categories(db: Session, tournament_id: int, payload: CategoryAreaAssignment) -> list[Category]:
    tournament = lock_tournament_or_404(db, tournament_id)
    area = area_of_tournament_or_422(db, tournament, payload.area_id) if payload.area_id is not None else None
    return _move_categories(db, _chosen_categories(db, tournament, payload), area)


def _chosen_categories(db: Session, tournament: Tournament, payload: CategoryAreaAssignment) -> list[Category]:
    has_filter = payload.age_division_id is not None or payload.gender is not None or payload.discipline is not None
    if payload.category_ids and has_filter:
        raise HTTPException(
            422,
            "Las categorías se eligen por lista de ids o por filtros (división de edad, género o modalidad), no por las dos a la vez",
        )
    if not payload.category_ids and not has_filter:
        raise HTTPException(
            422, "Falta indicar qué categorías: una lista de ids o un filtro (división de edad, género o modalidad)"
        )
    query = select(Category).where(Category.tournament_id == tournament.id).order_by(Category.id)
    if payload.category_ids:
        wanted = set(payload.category_ids)
        found = db.scalars(query.where(Category.id.in_(wanted))).all()
        if len(found) != len(wanted):
            raise HTTPException(422, "Alguna categoría no existe en este torneo")
        return list(found)
    if payload.age_division_id is not None:
        division = db.get(AgeDivision, payload.age_division_id)
        if division is None or division.tournament_id != tournament.id:
            raise HTTPException(422, "La división de edad no existe en este torneo")
        query = query.where(Category.age_division_id == division.id)
    if payload.gender is not None:
        query = query.where(Category.gender == payload.gender)
    if payload.discipline is not None:
        query = query.where(Category.discipline == payload.discipline)
    return list(db.scalars(query))


def _move_categories(db: Session, categories: list[Category], area: Area | None) -> list[Category]:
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
            append_to_queue(db, to_move, area)
    return changed
