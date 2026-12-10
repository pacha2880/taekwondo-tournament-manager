from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer

from app.config import firebase_project_id, secret_key
from app.database import get_session_factory
from app.models import TeamRole
from app.services import team
from app.services.firebase_auth import SigningKey, get_signing_key, is_firebase_token, verify_id_token

ALGORITHM = "HS256"
TOKEN_TTL = timedelta(hours=8)
# Los relojes de dos instancias (o un reloj que se resincroniza) pueden diferir unos segundos; sin
# margen, un token recién emitido se rechaza como "aún no válido" (iat en el futuro).
CLOCK_SKEW_LEEWAY = timedelta(seconds=30)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def create_access_token(username: str, roles: list[TeamRole] | None = None, team: bool = False) -> str:
    """`roles` va en el token solo como información para el cliente: los permisos se leen de la base en cada request."""
    now = datetime.now(timezone.utc)
    payload = {"sub": username, "iat": now, "exp": now + TOKEN_TTL}
    if team:  # distingue a un usuario del equipo del admin del `.env` aunque compartan nombre
        payload["team"] = True
    if roles is not None:
        payload["roles"] = sorted(role.value for role in roles)
    return jwt.encode(payload, secret_key(), algorithm=ALGORITHM)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def _token_claims(token: str) -> dict:
    try:
        payload = jwt.decode(
            token,
            secret_key(),
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub"]},
            leeway=CLOCK_SKEW_LEEWAY,
        )
    except jwt.ExpiredSignatureError:
        raise _unauthorized("El token venció; inicia sesión de nuevo") from None
    except jwt.InvalidTokenError:
        raise _unauthorized("Token inválido") from None
    return payload


def _reject_firebase_token(token: str, signing_key: SigningKey) -> None:
    """Un ID token de Firebase nunca da acceso a un endpoint del admin ni del equipo: verificado, `403`; inválido, `401`."""
    verify_id_token(token, firebase_project_id(), signing_key)
    raise HTTPException(status_code=403, detail="No tienes permiso para esta acción")


def _user_of(token: str, session_factory, signing_key: SigningKey) -> team.CurrentUser:
    if is_firebase_token(token):
        _reject_firebase_token(token, signing_key)
    claims = _token_claims(token)
    # Sesión corta: con `get_db` quedaría abierta mientras dura una respuesta en streaming (el SSE).
    with session_factory() as db:
        user = team.current_user(db, claims["sub"], team_token=bool(claims.get("team")))
    if user is None:
        raise _unauthorized("Token inválido")
    return user


def require_user(
    token: str | None = Depends(oauth2_scheme),
    session_factory=Depends(get_session_factory),
    signing_key: SigningKey = Depends(get_signing_key),
) -> team.CurrentUser:
    """Cualquier usuario con token válido: el admin del `.env` o un usuario del equipo activo."""
    if token is None:
        raise _unauthorized("No autenticado: falta el token de acceso")
    return _user_of(token, session_factory, signing_key)


def require_roles(*roles: TeamRole):
    """Dependencia que deja pasar a quien tenga alguno de `roles` (o `admin`, que siempre pasa) y devuelve su `username`,
    para las columnas «quién». Sin roles, es solo admin. Los permisos de cada endpoint están en la tabla «Permisos por
    endpoint» de docs/BACKLOG.md y en `tests/test_api_permissions.py`."""
    allowed = {TeamRole.ADMIN, *roles}

    def check_roles(user: team.CurrentUser = Depends(require_user)) -> str:
        if not allowed & user.roles:
            raise HTTPException(status_code=403, detail="No tienes permiso para esta acción")
        return user.username

    return check_roles


require_api_admin = require_roles()
require_control_table = require_roles(TeamRole.CONTROL_TABLE)
require_inspector = require_roles(TeamRole.INSPECTOR)
require_weigh_in = require_roles(TeamRole.WEIGH_IN)
require_awards = require_roles(TeamRole.AWARDS)
require_control_table_or_awards = require_roles(TeamRole.CONTROL_TABLE, TeamRole.AWARDS)


def is_admin_request(
    token: str | None = Depends(oauth2_scheme),
    session_factory=Depends(get_session_factory),
    signing_key: SigningKey = Depends(get_signing_key),
) -> bool:
    """Para lecturas públicas que con token de admin devuelven más: sin token, con el de un rol que no es `admin` o con
    el ID token de una cuenta de Firebase válido, es anónimo; con token inválido es 401."""
    if token is None:
        return False
    if is_firebase_token(token):
        verify_id_token(token, firebase_project_id(), signing_key)
        return False
    return TeamRole.ADMIN in _user_of(token, session_factory, signing_key).roles


ADMIN_ONLY = [Depends(require_api_admin)]
CONTROL_TABLE = [Depends(require_control_table)]
INSPECTOR = [Depends(require_inspector)]
WEIGH_IN = [Depends(require_weigh_in)]
AWARDS = [Depends(require_awards)]
CONTROL_TABLE_OR_AWARDS = [Depends(require_control_table_or_awards)]
# El esquema de `is_admin_request` ya queda en `security`; esto le suma la alternativa vacía (sin token) para que
# OpenAPI y Swagger lo muestren como opcional. FastAPI concatena las listas de `security`.
OPTIONAL_TOKEN = {"security": [{}]}
