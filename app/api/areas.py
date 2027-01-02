from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api_docs import TAG_AREAS, TAG_MATCHES, errors
from app.auth import ADMIN_ONLY, OPTIONAL_TOKEN, is_admin_request
from app.database import commit_and_refresh, get_db
from app.models import Area, Tournament
from app.schemas.areas import AreaCreate, AreaQueueUpdate, AreaRead, AreaUpdate, CategoryAreaAssignment
from app.schemas.base import Int4
from app.schemas.categories import CategoryRead
from app.schemas.matches import MatchMove, MatchRead, ScheduledMatchRead
from app.services import areas, queue
from app.services.access import get_visible_or_404
from app.services.brackets import read_match

router = APIRouter(prefix="/api/v1")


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
    tournament = get_visible_or_404(db, Tournament, tournament_id, is_admin)
    return sorted(tournament.areas, key=lambda area: area.id)


@router.post(
    "/tournaments/{tournament_id}/areas",
    tags=[TAG_AREAS],
    response_model=AreaRead,
    status_code=201,
    dependencies=ADMIN_ONLY,
    summary="Crear un área",
    description="Agrega un área de competición con su `name` (hasta 60 caracteres, único en el torneo: `Área 1`, "
    "`área 1` y `AREA  1` son la misma) y su `color` (`#RRGGBB`). Se puede en cualquier estado del torneo. Una "
    "área nueva empieza con la cola vacía: no recibe combates sola. Requiere token.",
    responses=errors({404: "El torneo no existe.", 409: "Ya hay un área con ese nombre en el torneo."}, auth=True),
)
def create_area(tournament_id: Int4, payload: AreaCreate, db: Session = Depends(get_db)):
    return commit_and_refresh(db, areas.create_area(db, tournament_id, payload))


@router.patch(
    "/areas/{area_id}",
    tags=[TAG_AREAS],
    response_model=AreaRead,
    dependencies=ADMIN_ONLY,
    summary="Editar un área",
    description="Cambia el `name` o el `color` del área; lo que no se envía no cambia, y ninguno admite `null` (422). El "
    "nombre no puede repetirse en el torneo (ver la creación), pero puede cambiar las mayúsculas o las tildes del suyo. "
    "Se puede en cualquier estado del torneo. Requiere token.",
    responses=errors({404: "El área no existe.", 409: "Ya hay un área con ese nombre en el torneo."}, auth=True),
)
def update_area(area_id: Int4, payload: AreaUpdate, db: Session = Depends(get_db)):
    return commit_and_refresh(db, areas.update_area(db, area_id, payload))


@router.delete(
    "/areas/{area_id}",
    tags=[TAG_AREAS],
    status_code=204,
    dependencies=ADMIN_ONLY,
    summary="Borrar un área",
    description="Borra el área. Los combates pendientes de cada categoría (o llave de exhibición) en ella pasan juntos, en "
    "el mismo orden, al final del área con menos carga (empate: la de menor `id`), conservando la fase y las marcas de "
    "inspección de sus combates; un combate llamado o listo sigue llamado o listo. Los combates terminados quedan sin "
    "área. La categoría que tenía esta área, o ninguna, toma la que recibe sus combates; la que tenía otra la conserva. Sin "
    "combates pendientes queda sin área (antes de iniciar, se reparten al iniciar). 409 si es la "
    "única área del torneo o si tiene un combate en combate (con rounds cargados y sin terminar). Se puede en cualquier "
    "estado del torneo. Requiere token.",
    responses=errors(
        {404: "El área no existe.", 409: "Es la única área del torneo, o tiene un combate en curso."}, auth=True
    ),
)
def delete_area(area_id: Int4, db: Session = Depends(get_db)):
    areas.delete_area(db, area_id)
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
    changed = areas.assign_area_to_categories(db, tournament_id, payload)
    db.commit()
    return changed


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
    return queue.read_queue(db, get_visible_or_404(db, Area, area_id, is_admin).id)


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
    queue.reorder_queue(db, area_id, payload.match_ids)
    reordered = queue.read_queue(db, area_id)
    db.commit()
    return reordered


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
    moved = read_match(db, queue.move_match(db, match_id, payload.area_id))
    db.commit()
    return moved
