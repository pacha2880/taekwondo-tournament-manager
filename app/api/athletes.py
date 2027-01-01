from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api_docs import TAG_ATHLETES, errors
from app.auth import ADMIN_ONLY
from app.database import commit_and_refresh, get_db
from app.models import Athlete, Tournament
from app.schemas.athletes import AthleteCreate, AthleteRead, AthleteSavedRead, AthleteUpdate
from app.schemas.base import Int4
from app.schemas.categories import CategoryRead
from app.services import athletes, categories
from app.services.access import get_or_404

router = APIRouter(prefix="/api/v1/athletes", tags=[TAG_ATHLETES])


@router.post(
    "",
    response_model=AthleteSavedRead,
    status_code=201,
    dependencies=ADMIN_ONLY,
    summary="Crear un atleta",
    description="Crea un atleta asignado a un club que ya existe. Hay que enviar el CI o declarar que no tiene con "
    "`has_no_ci` en `true`; si no, 422. El CI no puede repetirse y, si no cumple el formato, responde 422. `similar_athlete_ids` avisa de atletas con el mismo nombre "
    "(sin tildes ni mayúsculas) y la misma fecha de nacimiento: es solo un aviso, el atleta se guardó. Requiere token.",
    responses=errors({404: "El club no existe.", 409: "Ya existe un atleta con ese CI."}, auth=True),
)
def create_athlete(payload: AthleteCreate, db: Session = Depends(get_db)):
    return athletes.saved_athlete(db, commit_and_refresh(db, athletes.create_athlete(db, payload)))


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
    return athletes.search_athletes(db, q)


@router.get(
    "/{athlete_id}",
    response_model=AthleteRead,
    dependencies=ADMIN_ONLY,
    summary="Obtener un atleta",
    description="Devuelve un atleta por su id. Incluye fecha de nacimiento y peso, por eso requiere token.",
    responses=errors({404: "El atleta no existe."}, auth=True),
)
def get_athlete(athlete_id: Int4, db: Session = Depends(get_db)):
    return get_or_404(db, Athlete, athlete_id)


@router.get(
    "/{athlete_id}/eligible-categories",
    response_model=list[CategoryRead],
    dependencies=ADMIN_ONLY,
    summary="Listar las categorías en las que encaja un atleta",
    description="Devuelve, ordenadas por id, las categorías del torneo `tournament_id` que cumplen la regla de "
    "`POST /registrations` para este atleta (género, peso, edad y grupo de grado). Es la consulta inversa de "
    "`GET /categories/{id}/eligible-athletes`; la usará la inscripción pública. Con la estructura de la Copa Diamante "
    "un atleta encaja en una categoría de combate y en una de poomsae (una por modalidad). No mira si el atleta ya está inscrito ni el estado del "
    "torneo. Requiere token.",
    responses=errors({404: "El atleta o el torneo no existe."}, auth=True),
)
def list_eligible_categories(
    athlete_id: Int4,
    tournament_id: Annotated[Int4, Query(description="Torneo en el que se buscan las categorías.")],
    db: Session = Depends(get_db),
):
    athlete = get_or_404(db, Athlete, athlete_id)
    get_or_404(db, Tournament, tournament_id)
    return categories.eligible_categories(db, athlete, tournament_id)


@router.patch(
    "/{athlete_id}",
    response_model=AthleteSavedRead,
    dependencies=ADMIN_ONLY,
    summary="Actualizar un atleta",
    description="Modifica solo los campos que se envían (un `null` en un campo que no sea `ci` ni `height_cm` se ignora). `has_no_ci` en "
    "`true` borra el CI: enviar `ci` en `null` o vacío sin esa declaración responde 422. `height_cm` con `null` la borra. Si el cambio de **género, peso, grado o fecha de nacimiento** afecta inscripciones: en un torneo "
    "en `in_progress` se rechaza (409) si el atleta deja de cumplir las reglas de su categoría; en un torneo en "
    "`registration_open` o `weigh_in`, si deja de cumplirlas hay que confirmar con `confirm_withdrawal=true` (sin la "
    "confirmación responde 409 con las categorías afectadas y no cambia nada) y entonces su inscripción pasa sola a la "
    "categoría de la misma modalidad (combate o poomsae) del mismo torneo donde ahora encaja (en combate, pesaje `pending` sin pesos; `moved_registrations`) o, si no "
    "encaja en ninguna, se la retira (`withdrawn_category_ids`); en un torneo finalizado se permite y la inscripción "
    "no se toca. Un club nuevo pasa también a sus inscripciones de los torneos sin finalizar; las de uno finalizado conservan "
    "el club con el que compitió. La respuesta trae `similar_athlete_ids` (atletas parecidos, sin contarse a sí "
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
        description="Confirma el cambio cuando saca al atleta de su categoría en un torneo en `registration_open` o `weigh_in`: la inscripción pasa a la categoría de su misma modalidad donde ahora encaja o, si no encaja en ninguna, se retira.",
    ),
    db: Session = Depends(get_db),
):
    athlete = get_or_404(db, Athlete, athlete_id)
    moved, withdrawn = athletes.update_athlete(db, athlete, payload, confirm_withdrawal)
    return athletes.saved_athlete(db, commit_and_refresh(db, athlete), moved, withdrawn)
