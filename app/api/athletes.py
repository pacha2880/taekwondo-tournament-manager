"""Atletas para el admin: alta, lista con búsqueda, edición (con confirmación si el cambio saca al atleta de su
categoría) y categorías donde encaja."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api._common import commit_and_refresh, get_or_404
from app.api.categories import CATEGORY_READ_OPTIONS
from app.api.clubs import get_club_or_404
from app.api.tournaments import get_tournament_or_404
from app.api_docs import TAG_ATHLETES, errors
from app.auth import ADMIN_ONLY
from app.database import get_db
from app.models import Account, Athlete, Category
from app.schemas import AthleteCreate, AthleteRead, AthleteSavedRead, AthleteUpdate, CategoryRead, Int4
from app.services.athlete_search import search_athletes
from app.services.athlete_updates import CI_TAKEN_FOR_ADMIN, apply_athlete_update, ensure_ci_is_free, saved_athlete
from app.services.eligibility import category_mismatch

router = APIRouter(prefix="/api/v1/athletes", tags=[TAG_ATHLETES])


def get_athlete_or_404(db: Session, athlete_id: int) -> Athlete:
    return get_or_404(db, Athlete, athlete_id, "Atleta no encontrado")


def save_new_athlete(db: Session, payload: AthleteCreate, ci_taken: str, **fields) -> AthleteSavedRead:
    """Guarda un atleta nuevo, con su club ya revisado; `ci_taken` es el `detail` del 409 si su CI ya existe."""
    ensure_ci_is_free(db, payload.ci, None, ci_taken)
    athlete = Athlete(**payload.model_dump(), **fields)
    db.add(athlete)
    return saved_athlete(db, commit_and_refresh(db, athlete))


def save_athlete_update(
    db: Session, athlete: Athlete, payload: AthleteUpdate, confirm: bool, ci_taken: str, account: Account | None = None
) -> AthleteSavedRead:
    """El `PATCH` de un atleta, del admin o de su cuenta (`account`); `confirm` es `confirm_withdrawal`."""
    if payload.club_id is not None:
        get_club_or_404(db, payload.club_id)
    outcome = apply_athlete_update(db, athlete, payload, confirm, ci_taken, account=account)
    return saved_athlete(db, athlete, outcome)


@router.post(
    "",
    response_model=AthleteSavedRead,
    status_code=201,
    dependencies=ADMIN_ONLY,
    summary="Crear un atleta",
    description="Crea un atleta asignado a un club que ya existe. El CI es opcional; si se informa, no puede "
    "repetirse y, si no cumple el formato, responde 422. `similar_athlete_ids` avisa de atletas con el mismo nombre "
    "(sin tildes ni mayúsculas) y la misma fecha de nacimiento: es solo un aviso, el atleta se guardó. Requiere token.",
    responses=errors({404: "El club no existe.", 409: "Ya existe un atleta con ese CI."}, auth=True),
)
def create_athlete(payload: AthleteCreate, db: Session = Depends(get_db)):
    get_club_or_404(db, payload.club_id)
    return save_new_athlete(db, payload, CI_TAKEN_FOR_ADMIN)


@router.get(
    "",
    response_model=list[AthleteRead],
    dependencies=ADMIN_ONLY,
    summary="Listar atletas",
    description="Devuelve los atletas con su club, ordenados por nombre. Con `q` solo devuelve los que contienen ese "
    "texto en el nombre o en el CI, sin distinguir mayúsculas ni tildes (`perez` encuentra a `Pérez`). "
    "Incluye fecha de nacimiento y peso, por eso requiere token.",
    responses=errors(auth=True),
)
def list_athletes(
    q: str | None = Query(
        default=None, description="Texto a buscar en el nombre o en el CI. Si se omite o está vacío, devuelve todos."
    ),
    db: Session = Depends(get_db),
):
    return search_athletes(db, q)


@router.get(
    "/{athlete_id}",
    response_model=AthleteRead,
    dependencies=ADMIN_ONLY,
    summary="Obtener un atleta",
    description="Devuelve un atleta por su id. Incluye fecha de nacimiento y peso, por eso requiere token.",
    responses=errors({404: "El atleta no existe."}, auth=True),
)
def get_athlete(athlete_id: Int4, db: Session = Depends(get_db)):
    return get_athlete_or_404(db, athlete_id)


@router.get(
    "/{athlete_id}/eligible-categories",
    response_model=list[CategoryRead],
    dependencies=ADMIN_ONLY,
    summary="Listar las categorías en las que encaja un atleta",
    description="Devuelve, ordenadas por id, las categorías del torneo `tournament_id` que cumplen la regla de "
    "`POST /registrations` para este atleta (género, peso, edad y grupo de grado). Es la consulta inversa de "
    "`GET /categories/{id}/eligible-athletes`; la usará la inscripción pública. Con la estructura de la Copa Diamante "
    "un atleta normalmente encaja en exactamente una categoría. No mira si el atleta ya está inscrito ni el estado del "
    "torneo. Requiere token.",
    responses=errors({404: "El atleta o el torneo no existe."}, auth=True),
)
def list_eligible_categories(
    athlete_id: Int4,
    tournament_id: Annotated[Int4, Query(description="Torneo en el que se buscan las categorías.")],
    db: Session = Depends(get_db),
):
    athlete = get_athlete_or_404(db, athlete_id)
    get_tournament_or_404(db, tournament_id)
    categories = db.scalars(
        select(Category)
        .options(*CATEGORY_READ_OPTIONS)
        .where(Category.tournament_id == tournament_id)
        .order_by(Category.id)
    )
    return [c for c in categories if category_mismatch(athlete, c) is None]


@router.patch(
    "/{athlete_id}",
    response_model=AthleteSavedRead,
    dependencies=ADMIN_ONLY,
    summary="Actualizar un atleta",
    description="Modifica solo los campos que se envían (un `null` en un campo que no sea `ci` ni `height_cm` se ignora). `ci` con "
    "`null` o texto vacío lo borra; `height_cm` con `null` también. Si el cambio de **género, peso, grado o fecha de nacimiento** afecta inscripciones: en un torneo "
    "en `in_progress` se rechaza (409) si el atleta deja de cumplir las reglas de su categoría; en un torneo en "
    "`registration_open` o `weigh_in`, si deja de cumplirlas hay que confirmar con `confirm_withdrawal=true` (sin la "
    "confirmación responde 409 con las categorías afectadas y no cambia nada) y entonces su inscripción pasa sola a la "
    "categoría del mismo torneo donde ahora encaja (pesaje `pending` sin pesos; `moved_registrations`) o, si no "
    "encaja en ninguna, se la retira (`withdrawn_category_ids`); en un torneo finalizado se permite y la inscripción "
    "no se toca. La respuesta trae `similar_athlete_ids` (atletas parecidos, sin contarse a sí "
    "mismo). Requiere token.",
    responses=errors(
        {
            404: "El atleta o el club no existe.",
            409: "Ya existe otro atleta con ese CI, el atleta dejaría de encajar en un torneo en pesaje o en curso, o falta "
            "confirmar el retiro de categorías.",
        },
        auth=True,
    ),
)
def update_athlete(
    athlete_id: Int4,
    payload: AthleteUpdate,
    confirm_withdrawal: bool = Query(
        default=False,
        description="Confirma el cambio cuando saca al atleta de su categoría en un torneo en `registration_open` o `weigh_in`: la inscripción pasa a la categoría donde ahora encaja o, si no encaja en ninguna, se retira.",
    ),
    db: Session = Depends(get_db),
):
    return save_athlete_update(db, get_athlete_or_404(db, athlete_id), payload, confirm_withdrawal, CI_TAKEN_FOR_ADMIN)
