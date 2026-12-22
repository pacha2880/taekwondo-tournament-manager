from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api_docs import TAG_CATEGORIES, errors
from app.auth import ADMIN_ONLY, OPTIONAL_TOKEN, is_admin_request
from app.database import get_db
from app.models import Tournament
from app.schemas.base import Int4
from app.schemas.categories import CategoryStructureRead, CategoryStructureResult, CategoryStructureUpdate
from app.services import category_structure
from app.services.access import get_visible_or_404

router = APIRouter(prefix="/api/v1/tournaments", tags=[TAG_CATEGORIES])


@router.get(
    "/{tournament_id}/category-structure",
    response_model=CategoryStructureRead,
    summary="Obtener la estructura de categorías de un torneo",
    description="Devuelve los grupos de grado, las divisiones de edad y las divisiones de peso del torneo. Sus categorías "
    "(`GET /categories?tournament_id=`) son todas las combinaciones de grupo, género, edad y peso; Festival (la "
    "primera división de edad, fija) es una sola categoría por género. Es público, pero la de un torneo en "
    "preparación (`draft`) solo existe para quien manda token: sin token responde 404.",
    responses=errors({404: "El torneo no existe (o está en preparación y no se envió token)."}, auth=True),
    openapi_extra=OPTIONAL_TOKEN,
)
def get_category_structure(tournament_id: Int4, is_admin: bool = Depends(is_admin_request), db: Session = Depends(get_db)):
    return category_structure.describe_structure(get_visible_or_404(db, Tournament, tournament_id, is_admin))


@router.put(
    "/{tournament_id}/category-structure",
    response_model=CategoryStructureResult,
    dependencies=ADMIN_ONLY,
    summary="Reemplazar la estructura de categorías de un torneo",
    description="Reemplaza de una vez los grupos de grado y las divisiones de edad y peso (Festival es fijo y no se envía), y "
    "recalcula las categorías: las que siguen correspondiendo conservan su id, y las demás se crean o se borran. "
    "Solo con el torneo en `draft`. Responde 422 si la estructura no es válida, sin cambiar nada: el primer grupo "
    "empieza en `kup_10`, cada grupo y cada edad empieza después del anterior, el último grupo no se puede quitar "
    "(sigue último, con su id), la primera edad empieza en 10, los nombres no se repiten y los pesos van de menor a "
    "mayor. Con `validate_only=true` solo valida y devuelve cómo quedaría, sin guardar (los ids de lo nuevo no son "
    "definitivos). Requiere token.",
    responses=errors(
        {404: "El torneo no existe.", 409: "El torneo ya no está en preparación (`draft`)."}, auth=True
    ),
)
def update_category_structure(
    tournament_id: Int4,
    payload: CategoryStructureUpdate,
    validate_only: bool = Query(default=False, description="Si es `true`, valida y devuelve el resultado sin guardarlo."),
    db: Session = Depends(get_db),
):
    result = category_structure.replace_structure(db, tournament_id, payload)
    if validate_only:
        db.rollback()
    else:
        db.commit()
    return result
