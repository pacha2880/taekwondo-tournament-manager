"""Cuentas de Firebase y sus atletas (tablas «Cuentas con Firebase», «Una cuenta maneja sus atletas» e «Inscripción
pública» de la 0.13.0 en docs/BACKLOG.md).

La cuenta se crea en su primer request y no tiene roles del equipo: sus rutas van bajo `/api/v1/account`. Un atleta es
de a lo sumo una cuenta (`Athlete.account_id`); lo ajeno responde `404`, para no revelar que existe. Cada función hace
flush, no commit: lo hace quien llama.
"""

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import clock
from app.auth import token_claims, oauth2_scheme
from app.config import firebase_project_id
from app.database import get_db
from app.models import Account, Athlete, Registration
from app.services.athlete_search import fold
from app.services.firebase_auth import FirebaseIdentity, SigningKey, get_signing_key, is_firebase_token, verify_id_token

MAX_ATHLETES_PER_ACCOUNT = 200  # un instructor puede tener muchos alumnos; el tope frena la carga masiva


def require_account(
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    signing_key: SigningKey = Depends(get_signing_key),
) -> Account:
    """Dependencia de las rutas de la cuenta: verifica el ID token, crea la cuenta al primer request y copia `email` y
    `name` del token. La clave llega por `get_signing_key` (`app/services/firebase_auth.py`). `401` sin token, con token
    inválido o con la cuenta desactivada; `403` con el correo sin verificar o ausente, o con un token del login actual
    («Esta acción es solo para cuentas»); `503` si no se pueden bajar las claves de Google."""
    if token is None:
        raise HTTPException(
            status_code=401, detail="No autenticado: falta el token de acceso", headers={"WWW-Authenticate": "Bearer"}
        )
    if not is_firebase_token(token):
        token_claims(token)  # un token del login actual inválido sigue siendo 401
        raise HTTPException(status_code=403, detail="Esta acción es solo para cuentas")
    identity = verify_id_token(token, firebase_project_id(), signing_key)
    if not identity.email_verified:
        raise HTTPException(status_code=403, detail="Verifica tu correo para continuar")
    account = account_for_identity(db, identity)
    db.commit()
    if not account.is_active:
        raise HTTPException(status_code=401, detail="Token inválido", headers={"WWW-Authenticate": "Bearer"})
    return account


def _account_by_uid(db: Session, uid: str) -> Account | None:
    return db.scalar(select(Account).where(Account.firebase_uid == uid))


def account_for_identity(db: Session, identity: FirebaseIdentity) -> Account:
    """La cuenta del uid, creada si no existe (dos primeros requests a la vez dejan una sola) y con `email` y `name` al
    día."""
    account = _account_by_uid(db, identity.uid)
    if account is None:
        try:
            with db.begin_nested():
                account = Account(
                    firebase_uid=identity.uid, email=identity.email, name=identity.name, created_at=clock.utc_now().replace(tzinfo=None)
                )
                db.add(account)
        except IntegrityError:  # otro request creó la cuenta entre la búsqueda y el alta (`firebase_uid` único)
            account = _account_by_uid(db, identity.uid)
    account.email, account.name = identity.email, identity.name
    db.flush()
    return account


def owned_athlete_or_404(db: Session, account: Account, athlete_id: int) -> Athlete:
    """El atleta si es de la cuenta; si no existe o es de otra, `404` «Atleta no encontrado»."""
    athlete = db.scalar(select(Athlete).where(Athlete.id == athlete_id, Athlete.account_id == account.id))
    if athlete is None:
        raise HTTPException(status_code=404, detail="Atleta no encontrado")
    return athlete


def owned_registration_or_404(db: Session, account: Account, registration_id: int) -> Registration:
    """La inscripción si su atleta es de la cuenta; si no, `404` «Inscripción no encontrada»."""
    registration = db.scalar(
        select(Registration)
        .join(Athlete, Registration.athlete_id == Athlete.id)
        .where(Registration.id == registration_id, Athlete.account_id == account.id)
    )
    if registration is None:
        raise HTTPException(status_code=404, detail="Inscripción no encontrada")
    return registration


def search_accounts(db: Session, query: str | None) -> list[Account]:
    """Las cuentas por correo; con `query`, las que lo contienen en el correo o el nombre, sin mayúsculas ni tildes."""
    found = sorted(db.scalars(select(Account)).all(), key=lambda a: (fold(a.email), a.id))
    needle = fold((query or "").strip())
    if not needle:
        return found
    return [a for a in found if needle in fold(a.email) or needle in fold(a.name or "")]


def link_athlete(db: Session, athlete: Athlete, account: Account) -> Athlete:
    """El admin vincula el atleta a la cuenta; si ya tenía otra, pasa a esta. Nunca lo hace la cuenta con el CI."""
    athlete.account_id = account.id
    db.flush()
    return athlete


def unlink_athlete(db: Session, athlete: Athlete) -> Athlete:
    """El admin deja el atleta sin cuenta; sus inscripciones no cambian."""
    athlete.account_id = None
    db.flush()
    return athlete
