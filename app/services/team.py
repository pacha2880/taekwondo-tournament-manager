"""Usuarios del equipo del evento, sus roles y el login por contraseña (tabla «Usuarios y roles» de la 0.12.0 en
docs/BACKLOG.md).

El admin del `.env` es el superadmin: no tiene fila en `team_users` y siempre tiene `admin`. Las contraseñas se guardan
con Argon2 (`argon2-cffi`). Los roles y `is_active` se leen de la base en cada request, no del token, así que desactivar
a alguien o cambiarle los roles vale desde su próximo request. Cada función hace flush, no commit: lo hace quien llama.
"""

import secrets
from functools import cache
from typing import NamedTuple

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import admin_credentials
from app.models import TeamRole, TeamUser, TeamUserRole

_hasher = PasswordHasher()


class CurrentUser(NamedTuple):
    """Quién hace el request: su `username` va a las columnas «quién» y sus roles deciden los permisos."""

    username: str
    roles: frozenset[TeamRole]
    is_env_admin: bool = False


def hash_password(password: str) -> str:
    """Hash Argon2 de la contraseña, para `TeamUser.password_hash`."""
    return _hasher.hash(password)


@cache
def _dummy_hash() -> str:
    return hash_password("contraseña-que-nadie-usa")


def _password_matches(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def _admin_user() -> CurrentUser:
    return CurrentUser(admin_credentials()[0], frozenset({TeamRole.ADMIN}), is_env_admin=True)


def _team_user(db: Session, username: str) -> TeamUser | None:
    return db.scalars(select(TeamUser).where(TeamUser.username == username)).first()


def _as_current_user(user: TeamUser) -> CurrentUser:
    return CurrentUser(user.username, frozenset(user.roles))


def authenticate(db: Session, username: str, password: str) -> CurrentUser | None:
    """Login: primero el admin del `.env` (comparación de tiempo constante, como hoy), después un usuario del equipo
    activo con su contraseña. None si no coincide, si no existe o si está desactivado (el mismo 401 para los tres)."""
    admin_username, admin_password = admin_credentials()
    username_ok = secrets.compare_digest(username.encode(), admin_username.encode())
    password_ok = secrets.compare_digest(password.encode(), admin_password.encode())
    if username_ok and password_ok:
        return _admin_user()
    # Un nombre igual al del admin del `.env` (error de configuración) solo entra con la contraseña del `.env`.
    user = None if username_ok else _team_user(db, username)
    # Sin fila también se verifica un hash: así «no existe» no tarda menos que «contraseña equivocada».
    password_matches = _password_matches(user.password_hash if user else _dummy_hash(), password)
    if user is None or not user.is_active or not password_matches:
        return None
    return _as_current_user(user)


def current_user(db: Session, username: str, team_token: bool = False) -> CurrentUser | None:
    """El usuario del `sub` de un token ya verificado: el admin del `.env` o un usuario del equipo activo. None si ya
    no existe o está desactivado (401)."""
    # Un token de usuario del equipo (`team_token`) nunca resuelve como el admin del `.env`, aunque el nombre coincida.
    if not team_token and secrets.compare_digest(username.encode(), admin_credentials()[0].encode()):
        return _admin_user()
    user = _team_user(db, username)
    return _as_current_user(user) if user and user.is_active else None


def create_team_user(db: Session, username: str, password: str, roles: list[TeamRole]) -> TeamUser:
    """Crea un usuario del equipo. 409 si el `username` ya existe o es el del admin del `.env`."""
    taken = HTTPException(status_code=409, detail="Ya existe un usuario con ese nombre")
    if username.lower() == admin_credentials()[0].lower() or db.scalars(
        select(TeamUser).where(func.lower(TeamUser.username) == username.lower())
    ).first():
        raise taken
    user = TeamUser(
        username=username,
        password_hash=hash_password(password),
        role_rows=[TeamUserRole(role=role) for role in roles],
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:  # otro request creó el mismo `username` entre la consulta y el flush
        db.rollback()
        raise taken from None
    return user


def update_team_user(
    db: Session,
    user: TeamUser,
    password: str | None = None,
    roles: list[TeamRole] | None = None,
    is_active: bool | None = None,
) -> TeamUser:
    """Cambia lo que se envía; `roles` reemplaza la lista entera. No se borran usuarios: se desactivan."""
    if password is not None:
        user.password_hash = hash_password(password)
    if is_active is not None:
        user.is_active = is_active
    if roles is not None:
        # Se quitan y agregan solo las diferencias: reemplazar la fila de un rol que se queda chocaría con su clave.
        user.role_rows = [row for row in user.role_rows if row.role in roles]
        user.role_rows += [TeamUserRole(role=role) for role in roles if role not in user.roles]
    db.flush()
    return user
