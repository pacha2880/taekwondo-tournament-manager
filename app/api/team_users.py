from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api_docs import TAG_TEAM, errors
from app.auth import ADMIN_ONLY
from app.database import commit_and_refresh, get_db
from app.models import TeamUser
from app.schemas.base import Int4
from app.schemas.team import TeamUserCreate, TeamUserRead, TeamUserUpdate
from app.services import team

router = APIRouter(prefix="/api/v1", tags=[TAG_TEAM], dependencies=ADMIN_ONLY)


def _as_read(user: TeamUser) -> TeamUserRead:
    roles_in_same_order_on_any_database = sorted(user.roles)
    return TeamUserRead(
        id=user.id, username=user.username, roles=roles_in_same_order_on_any_database, is_active=user.is_active
    )


@router.post(
    "/team-users",
    response_model=TeamUserRead,
    status_code=201,
    summary="Crear un usuario del equipo",
    description="Crea un usuario con uno o más roles y su contraseña (se guarda con hash y nunca se devuelve). Inicia sesión con `POST /auth/login`. Los usuarios son del sistema, no de un torneo.",
    responses=errors({409: "El usuario ya existe o es el del administrador del servidor."}, auth=True),
)
def create_team_user(payload: TeamUserCreate, db: Session = Depends(get_db)):
    return _as_read(commit_and_refresh(db, team.create_team_user(db, payload)))


@router.get(
    "/team-users",
    response_model=list[TeamUserRead],
    summary="Listar los usuarios del equipo",
    description="Todos los usuarios del equipo, también los desactivados, por id. El administrador del servidor no figura: no tiene fila.",
    responses=errors(auth=True),
)
def list_team_users(db: Session = Depends(get_db)):
    return [_as_read(user) for user in team.list_team_users(db)]


@router.patch(
    "/team-users/{user_id}",
    response_model=TeamUserRead,
    summary="Editar un usuario del equipo",
    description="Cambia la contraseña, los roles (reemplazan la lista entera) o `is_active`; lo que no se envía no cambia. No se borran usuarios: se desactivan, y su token deja de servir en el siguiente request.",
    responses=errors({404: "Usuario no encontrado."}, auth=True),
)
def update_team_user(user_id: Int4, payload: TeamUserUpdate, db: Session = Depends(get_db)):
    return _as_read(commit_and_refresh(db, team.update_team_user(db, user_id, payload)))
