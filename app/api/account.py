"""Rutas de la cuenta de Firebase: sus atletas y su inscripción pública (tablas de la 0.13.0 en docs/BACKLOG.md). Cada
ruta usa `require_account` (`app/services/accounts.py`), no los roles del equipo."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.athletes import _withdraw_registrations_that_no_longer_fit, list_eligible_categories
from app.api.clubs import get_club_or_404
from app.api_docs import TAG_ACCOUNT, errors
from app.database import get_db
from app.models import Account, Athlete, Category, Registration
from app.schemas import (
    AccountRead,
    AthleteCreate,
    AthleteRead,
    AthleteSavedRead,
    AthleteUpdate,
    CategoryRead,
    Int4,
    RegistrationCreate,
    RegistrationRead,
)
from app.services.accounts import owned_athlete_or_404, require_account
from app.services.athlete_duplicates import similar_athlete_ids
from app.services.registration_rules import register_athlete, withdraw_registration_of_account

router = APIRouter(prefix="/api/v1/account", tags=[TAG_ACCOUNT])

CI_TAKEN = "Ya existe un atleta con ese CI. Pídele al organizador que lo vincule a tu cuenta"
SESSION_ERRORS = {
    403: "El correo de la cuenta no está verificado, o el token es del login del admin o del equipo (no de una cuenta).",
    503: "No se pudieron bajar las claves de Google para verificar el token.",
}


def _ensure_ci_is_free(db: Session, ci: str | None, athlete_id: int | None = None) -> None:
    if not ci:
        return
    query = select(Athlete).where(Athlete.ci == ci)
    if athlete_id is not None:
        query = query.where(Athlete.id != athlete_id)
    if db.scalar(query):
        raise HTTPException(status_code=409, detail=CI_TAKEN)


def _saved(db: Session, athlete: Athlete) -> AthleteSavedRead:
    similar = similar_athlete_ids(db, athlete.name, athlete.birth_date, athlete.ci, exclude_id=athlete.id)
    return AthleteSavedRead(**AthleteRead.model_validate(athlete).model_dump(), similar_athlete_ids=similar)


@router.get(
    "",
    response_model=AccountRead,
    summary="Ver mi cuenta",
    description="Devuelve la cuenta del ID token de Firebase (`Authorization: Bearer <idToken>`). La cuenta se crea en "
    "el primer request (primer login) y `email` y `name` se actualizan desde el token. El correo tiene que estar "
    "verificado en Firebase (403). Con la cuenta desactivada por el admin responde 401.",
    responses=errors(SESSION_ERRORS, auth=True),
)
def read_my_account(account: Account = Depends(require_account)):
    return account


@router.get(
    "/athletes",
    response_model=list[AthleteRead],
    summary="Listar mis atletas",
    description="Solo los atletas de la cuenta, ordenados por nombre, con CI, fecha de nacimiento y peso (son suyos).",
    responses=errors(SESSION_ERRORS, auth=True),
)
def list_my_athletes(account: Account = Depends(require_account), db: Session = Depends(get_db)):
    return db.scalars(select(Athlete).where(Athlete.account_id == account.id).order_by(Athlete.name)).all()


@router.post(
    "/athletes",
    response_model=AthleteSavedRead,
    status_code=201,
    summary="Crear un atleta de mi cuenta",
    description="Igual que `POST /athletes`, pero el atleta queda en la cuenta. El club tiene que ser uno de la lista "
    "(`GET /clubs`): si el suyo falta, lo crea el admin. Si el CI ya existe, responde 409 con el mensaje para pedirle "
    "al organizador que lo vincule a la cuenta: nunca se vincula solo con el CI. `similar_athlete_ids` avisa de atletas "
    "con el mismo nombre y fecha de nacimiento; es solo un aviso y no da acceso a esos atletas.",
    responses=errors({**SESSION_ERRORS, 404: "El club no existe.", 409: "Ya existe un atleta con ese CI."}, auth=True),
)
def create_my_athlete(payload: AthleteCreate, account: Account = Depends(require_account), db: Session = Depends(get_db)):
    get_club_or_404(db, payload.club_id)
    _ensure_ci_is_free(db, payload.ci)
    athlete = Athlete(**payload.model_dump(), account_id=account.id)
    db.add(athlete)
    db.commit()
    db.refresh(athlete)
    return _saved(db, athlete)


@router.get(
    "/athletes/{athlete_id}",
    response_model=AthleteRead,
    summary="Obtener un atleta de mi cuenta",
    description="Un atleta de la cuenta. Si no existe o es de otra cuenta o de ninguna, responde 404, sin revelar que existe.",
    responses=errors({**SESSION_ERRORS, 404: "El atleta no existe o no es de la cuenta."}, auth=True),
)
def read_my_athlete(athlete_id: Int4, account: Account = Depends(require_account), db: Session = Depends(get_db)):
    return owned_athlete_or_404(db, account, athlete_id)


@router.get(
    "/athletes/{athlete_id}/eligible-categories",
    response_model=list[CategoryRead],
    summary="Listar las categorías en las que encaja un atleta de mi cuenta",
    description="Como `GET /athletes/{id}/eligible-categories`, para los atletas de la cuenta: las categorías del torneo "
    "`tournament_id` que cumplen la regla de inscripción. Sirve para elegir en qué inscribirlo.",
    responses=errors({**SESSION_ERRORS, 404: "El atleta no existe o no es de la cuenta, o el torneo no existe."}, auth=True),
)
def list_my_athlete_eligible_categories(
    athlete_id: Int4,
    tournament_id: Annotated[Int4, Query(description="Torneo en el que se buscan las categorías.")],
    account: Account = Depends(require_account),
    db: Session = Depends(get_db),
):
    owned_athlete_or_404(db, account, athlete_id)
    return list_eligible_categories(athlete_id, tournament_id, db)


@router.patch(
    "/athletes/{athlete_id}",
    response_model=AthleteSavedRead,
    summary="Actualizar un atleta de mi cuenta",
    description="La misma regla que `PATCH /athletes/{id}`: solo cambian los campos enviados. Un CI repetido responde 409 "
    "con el mensaje para pedírselo al organizador. Si el cambio de género, peso, grado o fecha de nacimiento lo saca de "
    "una categoría con inscripciones abiertas, hay que confirmar con `confirm_withdrawal=true` y se lo retira (sin la "
    "confirmación, 409 con las categorías); con el torneo en pesaje o en curso, 409 sin remedio para la cuenta: esa "
    "corrección la hace el admin; en uno finalizado la inscripción no se toca. `similar_athlete_ids` avisa de atletas "
    "parecidos.",
    responses=errors(
        {
            **SESSION_ERRORS,
            404: "El atleta no existe o no es de la cuenta, o el club no existe.",
            409: "Ya existe otro atleta con ese CI, el atleta dejaría de encajar en un torneo en pesaje o en curso, o falta "
            "confirmar el retiro de categorías.",
        },
        auth=True,
    ),
)
def update_my_athlete(
    athlete_id: Int4,
    payload: AthleteUpdate,
    confirm_withdrawal: bool = Query(
        default=False,
        description="Confirma que el atleta sea retirado de las categorías de torneos en `registration_open` donde ya no encaja.",
    ),
    account: Account = Depends(require_account),
    db: Session = Depends(get_db),
):
    athlete = owned_athlete_or_404(db, account, athlete_id)
    changes = {
        field: value
        for field, value in payload.model_dump(exclude_unset=True).items()
        if value is not None or field in ("ci", "height_cm")
    }
    if "club_id" in changes:
        get_club_or_404(db, changes["club_id"])
    _ensure_ci_is_free(db, changes.get("ci"), athlete_id)
    _withdraw_registrations_that_no_longer_fit(db, athlete, changes, confirm_withdrawal)
    for field, value in changes.items():
        setattr(athlete, field, value)
    db.commit()
    db.refresh(athlete)
    return _saved(db, athlete)


@router.get(
    "/registrations",
    response_model=list[RegistrationRead],
    summary="Listar las inscripciones de mis atletas",
    description="Las inscripciones de los atletas de la cuenta, en el orden en que se hicieron, con la forma de "
    "`GET /registrations` (pesos incluidos: son suyos). Con `tournament_id` solo las de ese torneo.",
    responses=errors(SESSION_ERRORS, auth=True),
)
def list_my_registrations(
    tournament_id: Int4 | None = None, account: Account = Depends(require_account), db: Session = Depends(get_db)
):
    query = (
        select(Registration)
        .join(Athlete, Registration.athlete_id == Athlete.id)
        .options(selectinload(Registration.category).options(selectinload(Category.bracket), selectinload(Category.grade_group), selectinload(Category.age_division)))
        .where(Athlete.account_id == account.id)
        .order_by(Registration.id)
    )
    if tournament_id is not None:
        query = query.join(Registration.category).where(Category.tournament_id == tournament_id)
    return db.scalars(query).all()


@router.post(
    "/registrations",
    response_model=RegistrationRead,
    status_code=201,
    summary="Inscribir a un atleta de mi cuenta en una categoría",
    description="Las mismas reglas que `POST /registrations`: el torneo debe estar en `registration_open` (409), el "
    "atleta debe encajar en la categoría (422) y no puede estar inscrito dos veces en ella ni en otra categoría del mismo "
    "torneo (409). Queda inscrito al enviar, sin aprobación; las categorías donde encaja salen de "
    "`GET /account/athletes/{id}/eligible-categories`. Un atleta que no es de la cuenta responde 404.",
    responses=errors(
        {
            **SESSION_ERRORS,
            404: "El atleta no existe o no es de la cuenta, o la categoría no existe.",
            409: "Las inscripciones no están abiertas, o el atleta ya está inscrito en esa categoría o en otra del mismo torneo.",
        },
        auth=True,
    ),
)
def create_my_registration(
    payload: RegistrationCreate, account: Account = Depends(require_account), db: Session = Depends(get_db)
):
    athlete = owned_athlete_or_404(db, account, payload.athlete_id)
    return register_athlete(db, athlete, payload.category_id, by_account=account)


@router.delete(
    "/registrations/{registration_id}",
    status_code=204,
    summary="Retirar a un atleta de mi cuenta de una categoría",
    description="Borra la inscripción de un atleta de la cuenta, aunque la haya hecho el organizador, solo mientras el "
    "torneo está en `registration_open`; desde el pesaje retira solo el admin (409). Una inscripción ajena o inexistente "
    "responde 404.",
    responses=errors(
        {**SESSION_ERRORS, 404: "La inscripción no existe o no es de un atleta de la cuenta.", 409: "Las inscripciones no están abiertas."},
        auth=True,
    ),
)
def delete_my_registration(registration_id: Int4, account: Account = Depends(require_account), db: Session = Depends(get_db)):
    withdraw_registration_of_account(db, account, registration_id)
    return Response(status_code=204)
