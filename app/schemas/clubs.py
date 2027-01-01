from pydantic import BaseModel, Field

from app.schemas.base import OrmRead, name_up_to

ClubName = name_up_to(120)


class ClubBase(BaseModel):
    name: str = Field(max_length=120, description="Nombre del club. No puede repetirse, aunque cambien las mayúsculas, las tildes o los espacios.", examples=["Dojang Central"])


class ClubCreate(ClubBase):
    name: ClubName = Field(description="Nombre del club. No puede repetirse, aunque cambien las mayúsculas, las tildes o los espacios.", examples=["Dojang Central"])


class ClubUpdate(BaseModel):
    name: ClubName | None = Field(
        default=None, description="Nuevo nombre. No puede repetirse, aunque cambien las mayúsculas, las tildes o los espacios. Si no se envía, no cambia."
    )


class ClubRead(ClubBase, OrmRead):
    id: int = Field(description="Identificador del club.")
