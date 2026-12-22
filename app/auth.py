from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.config import firebase_project_id, secret_key
from app.database import get_db, get_session_factory
from app.models import Account, TeamRole
from app.services import team
from app.services.accounts import account_for_identity
from app.services.firebase_auth import SigningKey, get_signing_key, is_firebase_token, unauthorized, verify_id_token

ALGORITHM = "HS256"
TOKEN_TTL = timedelta(hours=8)
CLOCK_SKEW_LEEWAY = timedelta(seconds=30)
TEAM_USER_CLAIM = "team"

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def create_access_token(username: str, roles: list[TeamRole] | None = None, team: bool = False) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": username, "iat": now, "exp": now + TOKEN_TTL}
    if team:
        payload[TEAM_USER_CLAIM] = True
    if roles is not None:
        payload["roles"] = sorted(role.value for role in roles)
    return jwt.encode(payload, secret_key(), algorithm=ALGORITHM)


def token_claims(token: str) -> dict:
    try:
        return jwt.decode(
            token, secret_key(), algorithms=[ALGORITHM], options={"require": ["exp", "sub"]}, leeway=CLOCK_SKEW_LEEWAY
        )
    except jwt.ExpiredSignatureError:
        raise unauthorized("El token venció; inicia sesión de nuevo") from None
    except jwt.InvalidTokenError:
        raise unauthorized("Token inválido") from None


def _forbid_firebase_token_even_if_valid(token: str, signing_key: SigningKey) -> None:
    verify_id_token(token, firebase_project_id(), signing_key)
    raise HTTPException(403, "No tienes permiso para esta acción")


def _user_of(token: str, session_factory, signing_key: SigningKey) -> team.CurrentUser:
    if is_firebase_token(token):
        _forbid_firebase_token_even_if_valid(token, signing_key)
    claims = token_claims(token)
    with session_factory() as short_session:
        user = team.current_user(short_session, claims["sub"], team_token=bool(claims.get(TEAM_USER_CLAIM)))
    if user is None:
        raise unauthorized("Token inválido")
    return user


def require_user(
    token: str | None = Depends(oauth2_scheme),
    session_factory=Depends(get_session_factory),
    signing_key: SigningKey = Depends(get_signing_key),
) -> team.CurrentUser:
    if token is None:
        raise unauthorized("No autenticado: falta el token de acceso")
    return _user_of(token, session_factory, signing_key)


def require_roles(*roles: TeamRole):
    allowed = {TeamRole.ADMIN, *roles}

    def check_roles(user: team.CurrentUser = Depends(require_user)) -> str:
        if not allowed & user.roles:
            raise HTTPException(403, "No tienes permiso para esta acción")
        return user.username

    return check_roles


require_api_admin = require_roles()
require_control_table = require_roles(TeamRole.CONTROL_TABLE)
require_awards = require_roles(TeamRole.AWARDS)


def require_account(
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    signing_key: SigningKey = Depends(get_signing_key),
) -> Account:
    if token is None:
        raise unauthorized("No autenticado: falta el token de acceso")
    if not is_firebase_token(token):
        token_claims(token)
        raise HTTPException(403, "Esta acción es solo para cuentas")
    identity = verify_id_token(token, firebase_project_id(), signing_key)
    if not identity.email_verified:
        raise HTTPException(403, "Verifica tu correo para continuar")
    account = account_for_identity(db, identity)
    db.commit()
    if not account.is_active:
        raise unauthorized()
    return account


def is_admin_request(
    token: str | None = Depends(oauth2_scheme),
    session_factory=Depends(get_session_factory),
    signing_key: SigningKey = Depends(get_signing_key),
) -> bool:
    if token is None:
        return False
    if is_firebase_token(token):
        verify_id_token(token, firebase_project_id(), signing_key)
        return False
    return TeamRole.ADMIN in _user_of(token, session_factory, signing_key).roles


ADMIN_ONLY = [Depends(require_api_admin)]
CONTROL_TABLE = [Depends(require_control_table)]
INSPECTOR = [Depends(require_roles(TeamRole.INSPECTOR))]
WEIGH_IN = [Depends(require_roles(TeamRole.WEIGH_IN))]
AWARDS = [Depends(require_awards)]
CONTROL_TABLE_OR_AWARDS = [Depends(require_roles(TeamRole.CONTROL_TABLE, TeamRole.AWARDS))]
NO_TOKEN_SECURITY_ALTERNATIVE: dict = {}
OPTIONAL_TOKEN = {"security": [NO_TOKEN_SECURITY_ALTERNATIVE]}
