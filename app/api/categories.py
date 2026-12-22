from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api_docs import TAG_CATEGORIES, errors
from app.auth import ADMIN_ONLY, OPTIONAL_TOKEN, is_admin_request
from app.database import get_db
from app.models import Category, Discipline, Gender
from app.schemas.athletes import AthleteRead
from app.schemas.base import Int4
from app.schemas.categories import CategoryRead
from app.schemas.registrations import RegistrantRead
from app.services import categories, registrations
from app.services.access import get_visible_or_404, require_public_registrants

router = APIRouter(prefix="/api/v1/categories", tags=[TAG_CATEGORIES])


@router.get(
    "",
    response_model=list[CategoryRead],
    summary="Listar categorías",
    description=(
        "Devuelve las categorías en el orden en que se crearon. Filtros opcionales, combinables entre sí: "
        "`tournament_id` (solo las de ese torneo), `grade_group_id` (solo las de ese grupo de grado), `gender` "
        "(`male` o `female`), `discipline` (`sparring` o `poomsae`) y `has_registrants` (`true`: con al menos un inscrito; `false`: sin ninguno). "
        "Es público, pero sin token no incluye las categorías de torneos en preparación (`draft`), y el filtro "
        "`has_registrants` solo se acepta junto con un `tournament_id` cuyo torneo ya cerró las inscripciones "
        "(`weigh_in`, `in_progress` o `finished`); en otro caso responde 403. Con token no hay estas restricciones."
    ),
    responses=errors(
        {403: "Sin token, `has_registrants` sin un `tournament_id` cuya lista de inscritos ya sea pública."},
        auth=True,
    ),
    openapi_extra=OPTIONAL_TOKEN,
)
def list_categories(
    tournament_id: Int4 | None = None,
    grade_group_id: Int4 | None = None,
    gender: Gender | None = None,
    discipline: Discipline | None = None,
    has_registrants: bool | None = None,
    is_admin: bool = Depends(is_admin_request),
    db: Session = Depends(get_db),
):
    return categories.list_categories(db, is_admin, tournament_id, grade_group_id, gender, discipline, has_registrants)


@router.get(
    "/{category_id}",
    response_model=CategoryRead,
    summary="Obtener una categoría",
    description="Devuelve una categoría por su id. Es público, pero la de un torneo en preparación (`draft`) solo "
    "existe para quien manda token: sin token responde 404.",
    responses=errors({404: "La categoría no existe (o su torneo está en preparación y no se envió token)."}, auth=True),
    openapi_extra=OPTIONAL_TOKEN,
)
def get_category(category_id: Int4, is_admin: bool = Depends(is_admin_request), db: Session = Depends(get_db)):
    return get_visible_or_404(db, Category, category_id, is_admin)


@router.get(
    "/{category_id}/registrants",
    response_model=list[RegistrantRead],
    summary="Listar los inscritos de una categoría",
    description="Devuelve los atletas inscritos en la categoría, ordenados por nombre, solo con datos públicos: "
    "nombre, club y estado del pesaje `weigh_in_status` (nunca CI, fecha de nacimiento ni peso). Mientras la categoría no tiene llave "
    "(`has_bracket: false`) es lo que se muestra al público. Es público desde el Pesaje (`weigh_in`): sin token, "
    "con las inscripciones abiertas responde 403 y con el torneo en preparación (`draft`), 404. Con token, siempre.",
    responses=errors(
        {
            403: "Sin token, las inscripciones siguen abiertas: la lista se publica al llegar al Pesaje.",
            404: "La categoría no existe (o su torneo está en preparación y no se envió token).",
        },
        auth=True,
    ),
    openapi_extra=OPTIONAL_TOKEN,
)
def list_category_registrants(
    category_id: Int4, is_admin: bool = Depends(is_admin_request), db: Session = Depends(get_db)
):
    category = get_visible_or_404(db, Category, category_id, is_admin)
    require_public_registrants(category.tournament, is_admin)
    return registrations.list_registrants(db, category_id)


@router.get(
    "/{category_id}/eligible-athletes",
    response_model=list[AthleteRead],
    dependencies=ADMIN_ONLY,
    summary="Listar los atletas que encajan en una categoría",
    description="Devuelve, ordenados por nombre, los atletas que cumplen la regla de `POST /registrations` para esta "
    "categoría (género, peso, y en las categorías con estructura, edad y grupo de grado). Incluye a los que ya "
    "están inscritos, en esta o en otra categoría; para saber quién ya está inscrito usá "
    "`GET /registrations?category_id=`. Requiere token.",
    responses=errors({404: "La categoría no existe."}, auth=True),
)
def list_eligible_athletes(category_id: Int4, db: Session = Depends(get_db)):
    return categories.eligible_athletes(db, category_id)
