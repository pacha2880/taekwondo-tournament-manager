"""Usuarios del equipo del evento, sus roles y el login por contraseña (tabla «Usuarios y roles» de la 0.12.0 en
docs/BACKLOG.md).

El admin del `.env` es el superadmin: no tiene fila en `team_users` y siempre tiene `admin`. Las contraseñas se guardan
con Argon2 (`argon2-cffi`). Los roles y `is_active` se leen de la base en cada request, no del token, así que desactivar
a alguien o cambiarle los roles vale desde su próximo request. Cada función hace flush, no commit: lo hace quien llama.
"""

from typing import NamedTuple

from sqlalchemy.orm import Session

from app.models import TeamRole, TeamUser


class CurrentUser(NamedTuple):
    """Quién hace el request: su `username` va a las columnas «quién» y sus roles deciden los permisos."""

    username: str
    roles: frozenset[TeamRole]


def hash_password(password: str) -> str:
    """Hash Argon2 de la contraseña, para `TeamUser.password_hash`."""
    raise NotImplementedError


def authenticate(db: Session, username: str, password: str) -> CurrentUser | None:
    """Login: primero el admin del `.env` (comparación de tiempo constante, como hoy), después un usuario del equipo
    activo con su contraseña. None si no coincide, si no existe o si está desactivado (el mismo 401 para los tres)."""
    raise NotImplementedError


def current_user(db: Session, username: str) -> CurrentUser | None:
    """El usuario del `sub` de un token ya verificado: el admin del `.env` o un usuario del equipo activo. None si ya
    no existe o está desactivado (401)."""
    raise NotImplementedError


def create_team_user(db: Session, username: str, password: str, roles: list[TeamRole]) -> TeamUser:
    """Crea un usuario del equipo. 409 si el `username` ya existe o es el del admin del `.env`."""
    raise NotImplementedError


def update_team_user(
    db: Session,
    user: TeamUser,
    password: str | None = None,
    roles: list[TeamRole] | None = None,
    is_active: bool | None = None,
) -> TeamUser:
    """Cambia lo que se envía; `roles` reemplaza la lista entera. No se borran usuarios: se desactivan."""
    raise NotImplementedError
