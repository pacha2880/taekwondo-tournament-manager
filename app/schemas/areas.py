from pydantic import BaseModel, Field, field_validator

from app.models import Discipline, Gender, TournamentStatus
from app.schemas.base import Int4Id, OrmRead, name_up_to, no_repeats
from app.schemas.matches import ScheduledMatchRead

AreaName = name_up_to(60)
HEX_COLOR_REGEX = r"^#[0-9A-Fa-f]{6}$"


class AreaBase(BaseModel):
    name: str = Field(
        min_length=1,
        max_length=60,
        description="Nombre del área. No puede repetirse en el torneo, aunque cambien las mayúsculas, las tildes o los espacios.",
        examples=["Área 1"],
    )
    color: str = Field(
        pattern=HEX_COLOR_REGEX,
        description="Color con que se muestra el área en la pantalla pública, en hexadecimal `#RRGGBB`.",
        examples=["#1E88E5"],
    )


class AreaCreate(AreaBase):
    name: AreaName = Field(
        description="Nombre del área. No puede repetirse en el torneo, aunque cambien las mayúsculas, las tildes o los espacios.",
        examples=["Área 1"],
    )


class AreaUpdate(BaseModel):
    name: AreaName | None = Field(
        default=None,
        description="Nuevo nombre. No puede repetirse en el torneo, aunque cambien las mayúsculas, las tildes o los espacios. Si no se envía, no cambia.",
    )
    color: str | None = Field(
        default=None, pattern=HEX_COLOR_REGEX, description="Nuevo color `#RRGGBB`. Si no se envía, no cambia."
    )


class AreaRead(AreaBase, OrmRead):
    id: int = Field(description="Identificador del área.")
    tournament_id: int = Field(description="Id del torneo al que pertenece el área.")


class CategoryAreaAssignment(BaseModel):
    __doc__ = (
        "Asigna un área a muchas categorías del torneo a la vez: las de `category_ids`, o las que cumplen todos los\n"
        "filtros enviados (`age_division_id`, `gender`, `discipline`)."
    )

    area_id: Int4Id | None = Field(
        description="Id del área, del mismo torneo. `null` deja las categorías sin área (se reparten al iniciar)."
    )
    category_ids: list[Int4Id] | None = Field(
        default=None, max_length=1000, description="Categorías sueltas. No se combina con los filtros."
    )
    age_division_id: Int4Id | None = Field(
        default=None, description="Todas las categorías de esta división de edad (de la estructura del torneo)."
    )
    gender: Gender | None = Field(default=None, description="Todas las categorías de este género.")
    discipline: Discipline | None = Field(
        default=None, description="Todas las categorías de esta modalidad: `sparring` o `poomsae`."
    )


class AreaQueueUpdate(BaseModel):
    match_ids: list[Int4Id] = Field(
        max_length=1000,
        description="Exactamente los combates pendientes del área (sin rounds), en el nuevo orden. Los que no son "
        "pendientes conservan su número; los pendientes ocupan los demás en este orden.",
        examples=[[12, 15, 13]],
    )

    _check_matches = field_validator("match_ids")(no_repeats("un combate no puede repetirse en la cola"))


class LiveAreaRead(BaseModel):
    id: int = Field(description="Identificador del área.")
    name: str = Field(description="Nombre del área.")
    color: str = Field(description="Color del área, `#RRGGBB`.")
    current_match: ScheduledMatchRead | None = Field(
        description="Combate en curso en el área (tiene rounds y no terminó), o nulo si no hay ninguno."
    )
    next_matches: list[ScheduledMatchRead] = Field(
        description="Combates pendientes del área, en orden. Pueden tener un lado nulo mientras esperan al ganador de "
        "otro combate."
    )


class LiveBoardRead(BaseModel):
    tournament_id: int = Field(description="Id del torneo.")
    tournament_name: str = Field(description="Nombre del torneo.")
    status: TournamentStatus = Field(description="Estado del torneo.")
    areas: list[LiveAreaRead] = Field(description="Las áreas del torneo, por `id`.")
