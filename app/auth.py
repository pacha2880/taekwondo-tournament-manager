from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer

from app.config import secret_key
from app.database import get_session_factory
from app.models import TeamRole
from app.services import team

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


def _user_of(token: str, session_factory) -> team.CurrentUser:
    claims = _token_claims(token)
    # Sesión corta: con `get_db` quedaría abierta mientras dura una respuesta en streaming (el SSE).
    with session_factory() as db:
        user = team.current_user(db, claims["sub"], team_token=bool(claims.get("team")))
    if user is None:
        raise _unauthorized("Token inválido")
    return user


def require_user(token: str | None = Depends(oauth2_scheme), session_factory=Depends(get_session_factory)) -> team.CurrentUser:
    """Cualquier usuario con token válido: el admin del `.env` o un usuario del equipo activo."""
    if token is None:
        raise _unauthorized("No autenticado: falta el token de acceso")
    return _user_of(token, session_factory)


def require_api_admin(user: team.CurrentUser = Depends(require_user)) -> str:
    if TeamRole.ADMIN not in user.roles:
        raise HTTPException(status_code=403, detail="No tienes permiso para esta acción")
    return user.username


def is_admin_request(token: str | None = Depends(oauth2_scheme), session_factory=Depends(get_session_factory)) -> bool:
    """Para lecturas públicas que con token de admin devuelven más: sin token, o con el de un rol que no es `admin`,
    es anónimo; con token inválido es 401."""
    if token is None:
        return False
    return TeamRole.ADMIN in _user_of(token, session_factory).roles


ADMIN_ONLY = [Depends(require_api_admin)]
# El esquema de `is_admin_request` ya queda en `security`; esto le suma la alternativa vacía (sin token) para que
# OpenAPI y Swagger lo muestren como opcional. FastAPI concatena las listas de `security`.
OPTIONAL_TOKEN = {"security": [{}]}
