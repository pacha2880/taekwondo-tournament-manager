"""Áreas, área de cada categoría y cola de cada área (carril de la cola de la 0.11.0)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.lifecycle import is_hidden_from_public, require_in_progress_for_queue
from app.api.tournaments import get_visible_tournament_or_404, lock_tournament_or_404
from app.api_docs import TAG_AREAS, TAG_MATCHES, errors
from app.auth import ADMIN_ONLY, OPTIONAL_TOKEN, is_admin_request
from app.database import get_db
from app.models import Area, AgeDivision, Category, Match, Tournament
from app.schemas import (
    AreaCreate,
    AreaQueueUpdate,
    AreaRead,
    AreaUpdate,
    CategoryAreaAssignment,
    CategoryRead,
    Int4,
    MatchMove,
    MatchRead,
    ScheduledMatchRead,
)
from app.services.brackets import fill_athlete_details
from app.services.queue import area_queue, assign_category_areas, move_match, read_queue, reorder_queue
from app.services.queue import delete_area as delete_area_and_requeue

router = APIRouter(prefix="/api/v1")

AREA_NOT_FOUND = "Área no encontrada"
AREA_NOT_IN_TOURNAMENT = "El área no existe en este torneo"


def _get_area_or_404(db: Session, area_id: int) -> Area:
    area = db.get(Area, area_id)
    if not area:
        raise HTTPException(status_code=404, detail=AREA_NOT_FOUND)
    return area


def _lock_area_or_404(db: Session, area_id: int) -> Area:
    """El área con su torneo ya bloqueado (primero el torneo, siempre). Se vuelve a leer con el bloqueo: mientras
    esperaba, otro request pudo borrarla o cambiarla."""
    area = _get_area_or_404(db, area_id)
    lock_tournament_or_404(db, area.tournament_id)
    area = db.get(Area, area_id, populate_existing=True)
    if not area:
        raise HTTPException(status_code=404, detail=AREA_NOT_FOUND)
    return area


def _require_free_area_name(db: Session, tournament_id: int, name: str, own_id: int | None = None) -> None:
    taken = db.scalar(select(Area.id).where(Area.tournament_id == tournament_id, Area.name == name, Area.id != own_id))
    if taken is not None:
        raise HTTPException(status_code=409, detail="Ya hay un área con ese nombre en el torneo")


def _area_of_tournament_or_422(db: Session, tournament: Tournament, area_id: int) -> Area:
    area = db.get(Area, area_id)
    if area is None or area.tournament_id != tournament.id:
        raise HTTPException(status_code=422, detail=AREA_NOT_IN_TOURNAMENT)
    return area


@router.get(
    "/tournaments/{tournament_id}/areas",
    tags=[TAG_AREAS],
    response_model=list[AreaRead],
    summary="Listar las áreas de un torneo",
    description="Devuelve las áreas de competición del torneo, ordenadas por `id`. Un torneo nuevo nace con «Área 1» y "
    "«Área 2». Es público, pero con el torneo en preparación (`draft`) sin token responde 404.",
    responses=errors({404: "El torneo no existe (o está en preparación y no se envió token)."}, auth=True),
    openapi_extra=OPTIONAL_TOKEN,
)
def list_areas(tournament_id: Int4, is_admin: bool = Depends(is_admin_request), db: Session = Depends(get_db)):
    tournament = get_visible_tournament_or_404(db, tournament_id, is_admin)
    return sorted(tournament.areas, key=lambda area: area.id)


@router.post(
    "/tournaments/{tournament_id}/areas",
    tags=[TAG_AREAS],
    response_model=AreaRead,
    status_code=201,
    dependencies=ADMIN_ONLY,
    summary="Crear un área",
    description="Agrega un área de competición con su `name` (hasta 60 caracteres, único en el torneo) y su `color` "
    "(`#RRGGBB`). Se puede en cualquier estado del torneo. Una área nueva empieza con la cola vacía: no recibe "
    "combates sola. Requiere token.",
    responses=errors({404: "El torneo no existe.", 409: "Ya hay un área con ese nombre en el torneo."}, auth=True),
)
def create_area(tournament_id: Int4, payload: AreaCreate, db: Session = Depends(get_db)):
    tournament = lock_tournament_or_404(db, tournament_id)
    _require_free_area_name(db, tournament.id, payload.name)
    area = Area(tournament_id=tournament.id, **payload.model_dump())
    db.add(area)
    db.commit()
    db.refresh(area)
    return area


@router.patch(
    "/areas/{area_id}",
    tags=[TAG_AREAS],
    response_model=AreaRead,
    dependencies=ADMIN_ONLY,
    summary="Editar un área",
    description="Cambia el `name` o el `color` del área; lo que no se envía no cambia, y ninguno admite `null` (422). El "
    "nombre no puede repetirse en el torneo. Se puede en cualquier estado del torneo. Requiere token.",
    responses=errors({404: "El área no existe.", 409: "Ya hay un área con ese nombre en el torneo."}, auth=True),
)
def update_area(area_id: Int4, payload: AreaUpdate, db: Session = Depends(get_db)):
    area = _lock_area_or_404(db, area_id)
    changes = payload.model_dump(exclude_unset=True)
    emptied = [field for field, value in changes.items() if value is None]
    if emptied:
        raise HTTPException(status_code=422, detail=f"Estos campos no pueden quedar vacíos: {', '.join(emptied)}")
    if "name" in changes:
        _require_free_area_name(db, area.tournament_id, changes["name"], own_id=area.id)
    for field, value in changes.items():
        setattr(area, field, value)
    db.commit()
    db.refresh(area)
    return area


@router.delete(
    "/areas/{area_id}",
    tags=[TAG_AREAS],
    status_code=204,
    dependencies=ADMIN_ONLY,
    summary="Borrar un área",
    description="Borra el área. Cada categoría (o llave de exhibición) con combates pendientes en ella pasa entera, en "
    "el mismo orden, al final del área con menos carga (empate: la de menor `id`), conservando la fase y las marcas de "
    "inspección de sus combates; un combate llamado o listo sigue llamado o listo. Los combates terminados quedan sin "
    "área. Las categorías que tenían esta área quedan sin área (antes de iniciar, se reparten al iniciar). 409 si es la "
    "única área del torneo o si tiene un combate en combate (con rounds cargados y sin terminar). Se puede en cualquier "
    "estado del torneo. Requiere token.",
    responses=errors(
        {404: "El área no existe.", 409: "Es la única área del torneo, o tiene un combate en curso."}, auth=True
    ),
)
def delete_area(area_id: Int4, db: Session = Depends(get_db)):
    area = _lock_area_or_404(db, area_id)
    delete_area_and_requeue(db, area)
    db.commit()


@router.put(
    "/tournaments/{tournament_id}/category-areas",
    tags=[TAG_AREAS],
    response_model=list[CategoryRead],
    dependencies=ADMIN_ONLY,
    summary="Asignar el área de muchas categorías",
    description="Asigna `area_id` (o `null`: sin área) a varias categorías de una vez. Se eligen con `category_ids` (sueltas) "
    "o con `age_division_id`, `gender` y/o `discipline`, que se combinan con «y»; no se puede mezclar `category_ids` con un filtro ni "
    "enviar ninguno de los dos (422). Un id inexistente o de otro torneo también es 422, y entonces no cambia nada. "
    "Responde con las categorías que cambiaron (las que ya tenían esa área no). Con el torneo en curso, los combates "
    "pendientes de cada categoría que cambió pasan al final de la cola de la nueva área, en el mismo orden; los que ya "
    "están en combate o terminaron se quedan donde están. Antes de iniciar, las categorías sin área se reparten solas al "
    "iniciar. Se puede en cualquier estado del torneo. Requiere token.",
    responses=errors({404: "El torneo no existe."}, auth=True),
)
def assign_areas_to_categories(tournament_id: Int4, payload: CategoryAreaAssignment, db: Session = Depends(get_db)):
    tournament = lock_tournament_or_404(db, tournament_id)
    area = _area_of_tournament_or_422(db, tournament, payload.area_id) if payload.area_id is not None else None
    changed = assign_category_areas(db, _select_categories(db, tournament, payload), area)
    db.commit()
    return changed


def _select_categories(db: Session, tournament: Tournament, payload: CategoryAreaAssignment) -> list[Category]:
    has_filter = payload.age_division_id is not None or payload.gender is not None or payload.discipline is not None
    if payload.category_ids and has_filter:
        raise HTTPException(status_code=422, detail="`category_ids` no se combina con `age_division_id`, `gender` ni `discipline`")
    if not payload.category_ids and not has_filter:
        raise HTTPException(status_code=422, detail="Falta el selector: `category_ids`, `age_division_id`, `gender` o `discipline`")
    query = select(Category).where(Category.tournament_id == tournament.id).order_by(Category.id)
    if payload.category_ids:
        wanted = set(payload.category_ids)
        found = db.scalars(query.where(Category.id.in_(wanted))).all()
        if len(found) != len(wanted):
            raise HTTPException(status_code=422, detail="Alguna categoría no existe en este torneo")
        return list(found)
    if payload.age_division_id is not None:
        division = db.get(AgeDivision, payload.age_division_id)
        if division is None or division.tournament_id != tournament.id:
            raise HTTPException(status_code=422, detail="La división de edad no existe en este torneo")
        query = query.where(Category.age_division_id == division.id)
    if payload.gender is not None:
        query = query.where(Category.gender == payload.gender)
    if payload.discipline is not None:
        query = query.where(Category.discipline == payload.discipline)
    return list(db.scalars(query))


@router.get(
    "/areas/{area_id}/queue",
    tags=[TAG_AREAS],
    response_model=list[ScheduledMatchRead],
    summary="Cola de un área",
    description="Devuelve todos los combates del área, los terminados también, por `queue_position`. Cada uno trae su "
    "llave, los clubes y el área, y su fase (`phase`). Es público, pero con el torneo en preparación (`draft`) sin "
    "token responde 404.",
    responses=errors({404: "El área no existe (o su torneo está en preparación y no se envió token)."}, auth=True),
    openapi_extra=OPTIONAL_TOKEN,
)
def get_area_queue(area_id: Int4, is_admin: bool = Depends(is_admin_request), db: Session = Depends(get_db)):
    area = _get_area_or_404(db, area_id)
    if is_hidden_from_public(area.tournament) and not is_admin:
        raise HTTPException(status_code=404, detail=AREA_NOT_FOUND)
    return read_queue(db, area_queue(db, area.id))


@router.put(
    "/areas/{area_id}/queue",
    tags=[TAG_AREAS],
    response_model=list[ScheduledMatchRead],
    dependencies=ADMIN_ONLY,
    summary="Reordenar la cola de un área",
    description="Reemplaza de una vez el orden de los combates pendientes del área (sin rounds cargados). `match_ids` "
    "tiene que ser exactamente esos pendientes, sin repetir (422 si falta uno, sobra uno, es de otra área, está "
    "terminado o en combate, o se repite; no cambia nada). Los combates que no son pendientes conservan su número y "
    "los pendientes ocupan los demás en el orden enviado. Responde con la cola nueva. Solo con el torneo en curso. "
    "Requiere token.",
    responses=errors({404: "El área no existe.", 409: "El torneo no está en curso."}, auth=True),
)
def reorder_area_queue(area_id: Int4, payload: AreaQueueUpdate, db: Session = Depends(get_db)):
    area = _lock_area_or_404(db, area_id)
    require_in_progress_for_queue(area.tournament)
    reorder_queue(db, area, payload.match_ids)
    result = read_queue(db, area_queue(db, area.id))
    db.commit()
    return result


@router.post(
    "/matches/{match_id}/move",
    response_model=MatchRead,
    dependencies=ADMIN_ONLY,
    tags=[TAG_MATCHES],
    summary="Mover un combate a otra área",
    description="Pasa un combate pendiente (sin rounds cargados) al final de la cola del área `area_id`, que tiene que ser "
    "del mismo torneo (422 si no). Si es la misma área en la que está, pasa al final de ella. Conserva su fase y las "
    "marcas de inspección. No se elige la posición: para ubicarlo, reordenar después con `PUT /areas/{id}/queue`. 409 si "
    "está en combate, terminó o no entró a la cola (pase directo). Solo con el torneo en curso. Requiere token.",
    responses=errors(
        {
            404: "El combate no existe.",
            409: "El torneo no está en curso, o el combate no es un pendiente de la cola (en combate, terminado o pase directo).",
        },
        auth=True,
    ),
)
def move_match_to_area(match_id: Int4, payload: MatchMove, db: Session = Depends(get_db)):
    match = db.get(Match, match_id)
    if not match:
        raise HTTPException(status_code=404, detail="Combate no encontrado")
    tournament = lock_tournament_or_404(db, match.bracket.tournament_id)
    # Se vuelve a leer con el torneo ya bloqueado: mientras esperaba, otro request pudo mover o jugar el combate.
    match = db.get(Match, match_id, populate_existing=True)
    if not match:
        raise HTTPException(status_code=404, detail="Combate no encontrado")
    require_in_progress_for_queue(tournament)
    area = _area_of_tournament_or_422(db, tournament, payload.area_id)
    move_match(db, match, area)
    match_read = MatchRead.model_validate(match)
    fill_athlete_details(db, match.bracket.category_id, [match_read])
    db.commit()
    return match_read
