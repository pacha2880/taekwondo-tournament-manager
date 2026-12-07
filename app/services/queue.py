"""Cola de combates de cada área del día del evento (tablas de casos de la 0.11.0 en docs/BACKLOG.md).

Pendiente = combate de la cola con `status` `pending` y sin rounds; carga de un área = cuántos pendientes tiene. Cada función hace flush, no commit: lo hace quien llama.
Los números de una cola (`queue_position`) son 1..n sin huecos e incluyen a los terminados, que conservan el suyo.
"""

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Area, Athlete, Bracket, Category, Club, Match, MatchStatus, Tournament
from app.schemas import MatchRead, ScheduledMatchRead
from app.services.brackets import fill_athlete_details

# Con estas nace todo torneo (Abel: el club suele armar 2). La migración b2d7f4a91c38 repite los valores.
DEFAULT_AREAS = [("Área 1", "#1E88E5"), ("Área 2", "#43A047")]


def add_default_areas(tournament: Tournament) -> None:
    tournament.areas = [Area(name=name, color=color) for name, color in DEFAULT_AREAS]


def is_pending(match: Match) -> bool:
    return match.status == MatchStatus.PENDING and not match.round_scores


def is_in_combat(match: Match) -> bool:
    return match.status == MatchStatus.PENDING and bool(match.round_scores)


def area_queue(db: Session, area_id: int) -> list[Match]:
    """Los combates del área (terminados incluidos) por número de cola."""
    db.flush()
    return list(db.scalars(select(Match).where(Match.area_id == area_id).order_by(Match.queue_position, Match.id)))


def renumber_queues(db: Session, area_ids: set[int | None]) -> None:
    """Deja contiguos (1..n) los números de la cola de cada área, en el orden que ya tenían."""
    for area_id in area_ids - {None}:
        for position, match in enumerate(area_queue(db, area_id), start=1):
            match.queue_position = position


def area_loads(db: Session, areas: list[Area]) -> dict[int, int]:
    """Carga de cada área: sus combates pendientes."""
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
    """El área de menor carga; en un empate, la de menor id."""
    return min(loads, key=lambda area_id: (loads[area_id], area_id))


def _append_to_queue(db: Session, matches: list[Match], area: Area) -> None:
    """Pasa los combates al final de la cola de `area` (en el orden dado) y cierra los huecos de las colas que dejan."""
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
    """Reparto al iniciar: arma la cola de cada área con los combates pendientes de las llaves recién sorteadas.

    Cada categoría pelea entera en su área; las que no tienen se asignan al área de menor carga, de la que más combates
    tiene a la que menos. Dentro del área, por `round_number`, después orden de categoría y después `slot`.
    """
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
    """Pone los combates de una llave de exhibición nueva al final de `area`, o del área de menor carga si es None."""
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
    """Asigna `area` (o ninguna) a las categorías; con el torneo en curso, sus pendientes pasan al final de la nueva
    área en el mismo orden. Devuelve las categorías que cambiaron."""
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
    """Pasa un combate pendiente al final de la cola de `area` y deja contiguos los números de la cola que deja."""
    if match.area_id is None or not is_pending(match):
        raise HTTPException(status_code=409, detail="Solo se puede mover un combate pendiente de la cola, sin rounds cargados")
    _append_to_queue(db, [match], area)


def reorder_queue(db: Session, area: Area, match_ids: list[int]) -> None:
    """Reemplaza de una vez el orden de los pendientes del área, con la fila del área bloqueada.

    `match_ids` tiene que ser exactamente los pendientes del área (si no, 422). Los que no son pendientes conservan su
    número; los pendientes ocupan los demás en el orden recibido.
    """
    db.get(Area, area.id, populate_existing=True, with_for_update=True)
    pending = [match for match in area_queue(db, area.id) if is_pending(match)]
    if sorted(match_ids) != sorted(match.id for match in pending):
        raise HTTPException(
            status_code=422, detail="`match_ids` tiene que ser exactamente los combates pendientes del área, sin rounds"
        )
    by_id = {match.id: match for match in pending}
    for position, match_id in zip(sorted(match.queue_position for match in pending), match_ids):
        by_id[match_id].queue_position = position


def delete_area(db: Session, area: Area) -> None:
    """Borra el área. 409 si es la única del torneo o si tiene un combate en combate.

    Cada categoría (y cada llave de exhibición) con combates en el área pasa entera, en el mismo orden, al final del
    área de menor carga.
    """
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
    db.expire(area)  # sus colecciones se leyeron antes de mover: borrar el área no tiene que volver a tocarlas
    db.delete(area)


def read_queue(db: Session, matches: list[Match]) -> list[ScheduledMatchRead]:
    """Los combates como los lee quien muestra la cola: con llave, clubes y área.

    `estimated_start_at` queda nulo: lo llena la hora estimada (`app/services/schedule.py`) cuando se integre.
    """
    athlete_ids = {id_ for match in matches for id_ in (match.athlete_red_id, match.athlete_blue_id) if id_ is not None}
    club_names = dict(
        db.execute(select(Athlete.id, Club.name).join(Club).where(Athlete.id.in_(athlete_ids))).all()
    )
    reads = []
    for match in matches:
        bracket = match.bracket
        reads.append(ScheduledMatchRead(
            **MatchRead.model_validate(match).model_dump(),
            bracket_id=bracket.id,
            category_id=bracket.category_id,
            bracket_name=bracket.category.name if bracket.category else bracket.name,
            bracket_rounds=bracket.size.bit_length() - 1,
            rounds_to_win=bracket.rounds_to_win,
            athlete_red_club_name=club_names.get(match.athlete_red_id),
            athlete_blue_club_name=club_names.get(match.athlete_blue_id),
            area_name=match.area.name if match.area else None,
            area_color=match.area.color if match.area else None,
        ))
    # Los descalificados dependen de la categoría: una llamada por categoría de la cola, no por combate.
    for category_id in {read.category_id for read in reads}:
        fill_athlete_details(db, category_id, [read for read in reads if read.category_id == category_id])
    return reads
