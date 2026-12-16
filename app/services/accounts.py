from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import token_claims, oauth2_scheme
from app.config import firebase_project_id
from app.database import get_db
from app.models import Account, Athlete, Registration
from app.clock import utc_now_naive
from app.services.athlete_search import fold, matching
from app.services.firebase_auth import FirebaseIdentity, SigningKey, get_signing_key, is_firebase_token, unauthorized, verify_id_token

MAX_ATHLETES_PER_ACCOUNT = 200


def require_account(
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    signing_key: SigningKey = Depends(get_signing_key),
) -> Account:
    if token is None:
        raise unauthorized("No autenticado: falta el token de acceso")
    if not is_firebase_token(token):
        token_claims(token)
        raise HTTPException(status_code=403, detail="Esta acción es solo para cuentas")
    identity = verify_id_token(token, firebase_project_id(), signing_key)
    if not identity.email_verified:
        raise HTTPException(status_code=403, detail="Verifica tu correo para continuar")
    account = account_for_identity(db, identity)
    db.commit()
    if not account.is_active:
        raise unauthorized()
    return account


def _account_by_uid(db: Session, uid: str) -> Account | None:
    return db.scalar(select(Account).where(Account.firebase_uid == uid))


def account_for_identity(db: Session, identity: FirebaseIdentity) -> Account:
    account = _account_by_uid(db, identity.uid)
    if account is None:
        try:
            with db.begin_nested():
                account = Account(firebase_uid=identity.uid, email=identity.email, name=identity.name, created_at=utc_now_naive())
                db.add(account)
        except IntegrityError:
            account = _account_by_uid(db, identity.uid)
    account.email, account.name = identity.email, identity.name
    db.flush()
    return account


def owned_athlete_or_404(db: Session, account: Account, athlete_id: int) -> Athlete:
    athlete = db.scalar(select(Athlete).where(Athlete.id == athlete_id, Athlete.account_id == account.id))
    if athlete is None:
        raise HTTPException(status_code=404, detail="Atleta no encontrado")
    return athlete


def owned_registration_or_404(db: Session, account: Account, registration_id: int) -> Registration:
    registration = db.scalar(
        select(Registration)
        .join(Athlete, Registration.athlete_id == Athlete.id)
        .where(Registration.id == registration_id, Athlete.account_id == account.id)
    )
    if registration is None:
        raise HTTPException(status_code=404, detail="Inscripción no encontrada")
    return registration


def search_accounts(db: Session, query: str | None) -> list[Account]:
    accounts = sorted(db.scalars(select(Account)).all(), key=lambda a: (fold(a.email), a.id))
    return matching(accounts, query, lambda a: (a.email, a.name))


def link_athlete(db: Session, athlete: Athlete, account: Account) -> Athlete:
    athlete.account_id = account.id
    db.flush()
    return athlete


def unlink_athlete(db: Session, athlete: Athlete) -> Athlete:
    athlete.account_id = None
    db.flush()
    return athlete
