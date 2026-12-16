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
    username: str
    roles: frozenset[TeamRole]
    is_env_admin: bool = False


def hash_password(password: str) -> str:
    return _hasher.hash(password)


@cache
def _hash_to_verify_without_a_user_so_it_takes_as_long() -> str:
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
    admin_username, admin_password = admin_credentials()
    is_env_admin_username = secrets.compare_digest(username.encode(), admin_username.encode())
    password_ok = secrets.compare_digest(password.encode(), admin_password.encode())
    if is_env_admin_username and password_ok:
        return _admin_user()
    user = None if is_env_admin_username else _team_user(db, username)
    password_matches = _password_matches(
        user.password_hash if user else _hash_to_verify_without_a_user_so_it_takes_as_long(), password
    )
    if user is None or not user.is_active or not password_matches:
        return None
    return _as_current_user(user)


def current_user(db: Session, username: str, team_token: bool = False) -> CurrentUser | None:
    if not team_token and secrets.compare_digest(username.encode(), admin_credentials()[0].encode()):
        return _admin_user()
    user = _team_user(db, username)
    return _as_current_user(user) if user and user.is_active else None


def create_team_user(db: Session, username: str, password: str, roles: list[TeamRole]) -> TeamUser:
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
    except IntegrityError:
        db.rollback()
        raise taken from None
    return user


def _touch_only_the_role_rows_that_change(user: TeamUser, roles: list[TeamRole]) -> None:
    user.role_rows = [row for row in user.role_rows if row.role in roles]
    user.role_rows += [TeamUserRole(role=role) for role in roles if role not in user.roles]


def update_team_user(
    db: Session,
    user: TeamUser,
    password: str | None = None,
    roles: list[TeamRole] | None = None,
    is_active: bool | None = None,
) -> TeamUser:
    if password is not None:
        user.password_hash = hash_password(password)
    if is_active is not None:
        user.is_active = is_active
    if roles is not None:
        _touch_only_the_role_rows_that_change(user, roles)
    db.flush()
    return user
