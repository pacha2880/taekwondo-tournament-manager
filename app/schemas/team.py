from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import USERNAME_LENGTH, TeamRole
from app.schemas.base import OrmRead, no_repeats


class TokenResponse(BaseModel):
    access_token: str = Field(description="Token JWT para enviar como `Authorization: Bearer <token>`.")
    token_type: str = Field(default="bearer", description="Siempre `bearer`.")
    expires_in: int = Field(description="Segundos que faltan para que el token venza (8 horas).", examples=[28800])
    roles: list[TeamRole] = Field(
        description="Roles del usuario que inició sesión. El administrador del servidor tiene `admin`.",
        examples=[["admin"]],
    )


class CurrentUserRead(BaseModel):
    username: str = Field(description="Usuario dueño del token.", examples=["mesa1"])
    roles: list[TeamRole] = Field(description="Sus roles: puede lo de todos ellos.", examples=[["control_table"]])


TeamRoles = Annotated[list[TeamRole], Field(min_length=1, max_length=len(TeamRole))]


class TeamUserCreate(BaseModel):
    username: str = Field(
        min_length=1,
        max_length=USERNAME_LENGTH,
        description="Usuario con el que inicia sesión. No puede repetirse ni ser el del administrador del servidor.",
        examples=["mesa1"],
    )
    password: str = Field(min_length=8, max_length=128, description="Contraseña, de 8 caracteres o más. Se guarda con hash.")
    roles: TeamRoles = Field(description="Uno o más roles, sin repetir.", examples=[["inspector", "weigh_in"]])

    _check_roles = field_validator("roles")(no_repeats("un rol no puede repetirse"))


class TeamUserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str | None = Field(
        default=None, min_length=8, max_length=128, description="Contraseña nueva. Si no se envía, no cambia."
    )
    roles: TeamRoles | None = Field(
        default=None, description="Roles nuevos: reemplazan la lista entera. Si no se envía, no cambia."
    )
    is_active: bool | None = Field(
        default=None,
        description="`false` desactiva al usuario: ya no inicia sesión y su token deja de servir. Si no se envía, no cambia.",
    )

    _check_roles = field_validator("roles")(no_repeats("un rol no puede repetirse"))


class TeamUserRead(OrmRead):
    id: int = Field(description="Identificador del usuario.")
    username: str = Field(description="Usuario con el que inicia sesión.")
    roles: list[TeamRole] = Field(description="Sus roles.")
    is_active: bool = Field(description="`false` si está desactivado (no se borran usuarios).")
