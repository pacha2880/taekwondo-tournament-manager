"""Login por contraseña (admin del `.env` y equipo) y `/auth/me`."""

from fastapi import APIRouter, Depends, Form, HTTPException
from sqlalchemy.orm import Session

from app.api_docs import TAG_AUTH, errors
from app.auth import TOKEN_TTL, create_access_token, require_user
from app.database import get_db
from app.schemas import CurrentUserRead, TokenResponse
from app.services import team

router = APIRouter(prefix="/api/v1/auth", tags=[TAG_AUTH])


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Iniciar sesión",
    description="Recibe `username` y `password` como formulario (`application/x-www-form-urlencoded`) y devuelve un token JWT que dura 8 horas, con los roles del usuario. Sirve el administrador del servidor y los usuarios del equipo (activos). Se envía luego como `Authorization: Bearer <token>`.",
    responses=errors({401: "Usuario o contraseña incorrectos (el mismo mensaje si el usuario no existe o está desactivado)."}),
)
def login(
    username: str = Form(description="Usuario del administrador o del equipo."),
    password: str = Form(description="Contraseña."),
    db: Session = Depends(get_db),
):
    user = team.authenticate(db, username, password)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Usuario o contraseña incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )
    roles = sorted(user.roles)
    return TokenResponse(
        access_token=create_access_token(user.username, roles, team=not user.is_env_admin),
        expires_in=int(TOKEN_TTL.total_seconds()),
        roles=roles,
    )


@router.get(
    "/me",
    response_model=CurrentUserRead,
    summary="Quién soy",
    description="Usuario y roles del token, leídos de la base en este momento (un cambio de roles vale en el siguiente request).",
    responses=errors(auth=True),
)
def read_current_user(user: team.CurrentUser = Depends(require_user)):
    return CurrentUserRead(username=user.username, roles=sorted(user.roles))
