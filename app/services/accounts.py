"""Cuentas de Firebase y sus atletas (tablas «Cuentas con Firebase», «Una cuenta maneja sus atletas» e «Inscripción
pública» de la 0.13.0 en docs/BACKLOG.md).

La cuenta se crea en su primer request y no tiene roles del equipo: sus rutas van bajo `/api/v1/account`. Un atleta es
de a lo sumo una cuenta (`Athlete.account_id`); lo ajeno responde `404`, para no revelar que existe. Cada función hace
flush, no commit: lo hace quien llama.
"""

from fastapi import Depends
from sqlalchemy.orm import Session

from app.auth import oauth2_scheme
from app.database import get_db
from app.models import Account, Athlete, Registration
from app.services.firebase_auth import FirebaseIdentity


def require_account(token: str | None = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> Account:
    """Dependencia de las rutas de la cuenta: verifica el ID token, crea la cuenta al primer request y copia `email` y
    `name` del token. La clave llega por `get_signing_key` (`app/services/firebase_auth.py`). `401` sin token, con token
    inválido o con la cuenta desactivada; `403` con el correo sin verificar o ausente, o con un token del login actual
    («Esta acción es solo para cuentas»); `503` si no se pueden bajar las claves de Google."""
    raise NotImplementedError("0.13.0: carril de cuentas")


def account_for_identity(db: Session, identity: FirebaseIdentity) -> Account:
    """La cuenta del uid, creada si no existe (dos primeros requests a la vez dejan una sola) y con `email` y `name` al
    día."""
    raise NotImplementedError("0.13.0: carril de cuentas")


def owned_athlete_or_404(db: Session, account: Account, athlete_id: int) -> Athlete:
    """El atleta si es de la cuenta; si no existe o es de otra, `404` «Atleta no encontrado»."""
    raise NotImplementedError("0.13.0: carril de cuentas")


def owned_registration_or_404(db: Session, account: Account, registration_id: int) -> Registration:
    """La inscripción si su atleta es de la cuenta; si no, `404` «Inscripción no encontrada»."""
    raise NotImplementedError("0.13.0: carril de cuentas")


def search_accounts(db: Session, query: str | None) -> list[Account]:
    """Las cuentas por correo; con `query`, las que lo contienen en el correo o el nombre, sin mayúsculas ni tildes."""
    raise NotImplementedError("0.13.0: carril de cuentas")


def link_athlete(db: Session, athlete: Athlete, account: Account) -> Athlete:
    """El admin vincula el atleta a la cuenta; si ya tenía otra, pasa a esta. Nunca lo hace la cuenta con el CI."""
    raise NotImplementedError("0.13.0: carril de cuentas")


def unlink_athlete(db: Session, athlete: Athlete) -> Athlete:
    """El admin deja el atleta sin cuenta; sus inscripciones no cambian."""
    raise NotImplementedError("0.13.0: carril de cuentas")
