from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api_docs import TAG_ACCOUNT, errors
from app.auth import ADMIN_ONLY
from app.database import commit_and_refresh, get_db
from app.models import Account, Athlete
from app.schemas.accounts import AccountRead, AccountUpdate
from app.schemas.athletes import AthleteAccountLink, AthleteRead
from app.schemas.base import Int4
from app.services import accounts
from app.services.access import get_or_404

router = APIRouter(prefix="/api/v1", dependencies=ADMIN_ONLY, tags=[TAG_ACCOUNT])


@router.get(
    "/accounts",
    response_model=list[AccountRead],
    summary="Listar las cuentas",
    description="Las cuentas de Firebase ordenadas por correo. Con `q` solo las que contienen ese texto en el correo o en "
    "el nombre, sin distinguir mayúsculas ni tildes. Sirve para elegir a qué cuenta vincular un atleta. Requiere token "
    "de admin.",
    responses=errors(auth=True),
)
def list_accounts(
    q: str | None = Query(default=None, description="Texto a buscar en el correo o el nombre. Si se omite o está vacío, devuelve todas."),
    db: Session = Depends(get_db),
):
    return accounts.search_accounts(db, q)


@router.patch(
    "/accounts/{account_id}",
    response_model=AccountRead,
    summary="Desactivar o reactivar una cuenta",
    description="Con `is_active` en `false` la cuenta da 401 desde su próximo request; con `true` se reactiva. No se borran "
    "cuentas. Requiere token de admin.",
    responses=errors({404: "La cuenta no existe."}, auth=True),
)
def update_account(account_id: Int4, payload: AccountUpdate, db: Session = Depends(get_db)):
    account = get_or_404(db, Account, account_id)
    account.is_active = payload.is_active
    return commit_and_refresh(db, account)


@router.put(
    "/athletes/{athlete_id}/account",
    response_model=AthleteRead,
    summary="Vincular un atleta a una cuenta",
    description="El admin deja el atleta en la cuenta `account_id`; si ya tenía otra, pasa a esta. Es la salida cuando una "
    "cuenta no puede crear un atleta porque su CI ya existe: la cuenta nunca lo reclama sola. Requiere token de admin.",
    responses=errors({404: "El atleta o la cuenta no existe."}, auth=True),
)
def link_athlete_to_account(athlete_id: Int4, payload: AthleteAccountLink, db: Session = Depends(get_db)):
    athlete = get_or_404(db, Athlete, athlete_id)
    athlete.account_id = get_or_404(db, Account, payload.account_id).id
    return commit_and_refresh(db, athlete)


@router.delete(
    "/athletes/{athlete_id}/account",
    response_model=AthleteRead,
    summary="Desvincular un atleta de su cuenta",
    description="Deja al atleta sin cuenta; sus inscripciones no cambian. Requiere token de admin.",
    responses=errors({404: "El atleta no existe."}, auth=True),
)
def unlink_athlete_from_account(athlete_id: Int4, db: Session = Depends(get_db)):
    athlete = get_or_404(db, Athlete, athlete_id)
    athlete.account_id = None
    return commit_and_refresh(db, athlete)
