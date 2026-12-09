"""Usuarios del equipo del evento: los crea y administra el admin."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api_docs import TAG_TEAM, errors
from app.auth import ADMIN_ONLY
from app.database import get_db
from app.models import TeamUser
from app.schemas import Int4, TeamUserCreate, TeamUserRead, TeamUserUpdate
from app.services import team

def as_read(user: TeamUser) -> TeamUserRead:
    """Con los roles siempre ordenados: el orden de la base no es el mismo en SQLite y en Postgres."""
    return TeamUserRead(id=user.id, username=user.username, roles=sorted(user.roles), is_active=user.is_active)


router = APIRouter(prefix="/api/v1", tags=[TAG_TEAM], dependencies=ADMIN_ONLY)


@router.post(
    "/team-users",
    response_model=TeamUserRead,
    status_code=201,
    summary="Crear un usuario del equipo",
    description="Crea un usuario con uno o más roles y su contraseña (se guarda con hash y nunca se devuelve). Inicia sesión con `POST /auth/login`. Los usuarios son del sistema, no de un torneo.",
    responses=errors({409: "El usuario ya existe o es el del administrador del servidor."}, auth=True),
)
def create_team_user(payload: TeamUserCreate, db: Session = Depends(get_db)):
    user = team.create_team_user(db, payload.username, payload.password, payload.roles)
    db.commit()
    return as_read(user)


@router.get(
    "/team-users",
    response_model=list[TeamUserRead],
    summary="Listar los usuarios del equipo",
    description="Todos los usuarios del equipo, también los desactivados, por id. El administrador del servidor no figura: no tiene fila.",
    responses=errors(auth=True),
)
def list_team_users(db: Session = Depends(get_db)):
    return [as_read(user) for user in db.scalars(select(TeamUser).order_by(TeamUser.id))]


@router.patch(
    "/team-users/{user_id}",
    response_model=TeamUserRead,
    summary="Editar un usuario del equipo",
    description="Cambia la contraseña, los roles (reemplazan la lista entera) o `is_active`; lo que no se envía no cambia. No se borran usuarios: se desactivan, y su token deja de servir en el siguiente request.",
    responses=errors({404: "Usuario no encontrado."}, auth=True),
)
def update_team_user(user_id: Int4, payload: TeamUserUpdate, db: Session = Depends(get_db)):
    user = db.get(TeamUser, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    team.update_team_user(db, user, payload.password, payload.roles, payload.is_active)
    db.commit()
    return as_read(user)
