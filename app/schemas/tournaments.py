import datetime
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.models import TournamentStatus
from app.schemas.base import OrmRead, StoredUtc, name_up_to

TournamentText = name_up_to(150)


class TournamentBase(BaseModel):
    name: str = Field(max_length=150, description="Nombre del torneo.", examples=["Copa Cochabamba"])
    date: datetime.date = Field(description="Fecha del torneo (`YYYY-MM-DD`).", examples=["2026-11-15"])
    location: str = Field(max_length=150, description="Lugar donde se realiza.", examples=["Cochabamba, Bolivia"])


class TournamentCreate(TournamentBase):
    name: TournamentText = Field(description="Nombre del torneo.", examples=["Copa Cochabamba"])
    location: TournamentText = Field(description="Lugar donde se realiza.", examples=["Cochabamba, Bolivia"])


PointsField = Annotated[int, Field(ge=0, le=1000)]


class TournamentPoints(BaseModel):
    points_gold: PointsField = Field(description="Puntos del ranking por cada oro (con pelea). Por defecto 7.")
    points_silver: PointsField = Field(description="Puntos del ranking por cada plata. Por defecto 3.")
    points_bronze: PointsField = Field(description="Puntos del ranking por cada bronce. Por defecto 1.")
    points_without_fight: PointsField = Field(
        description="Puntos del ranking por cada único inscrito de una categoría sin llave (no suma como oro). Por defecto 1."
    )
    points_festival: PointsField = Field(
        description="Puntos del ranking por cada niño inscrito en una categoría Festival. Por defecto 7."
    )


class TournamentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    points_gold: PointsField | None = Field(
        default=None, description="Nuevos puntos por oro, de 0 a 1000. Solo en `draft`. Si no se envía, no cambia."
    )
    points_silver: PointsField | None = Field(
        default=None, description="Nuevos puntos por plata, de 0 a 1000. Solo en `draft`. Si no se envía, no cambia."
    )
    points_bronze: PointsField | None = Field(
        default=None, description="Nuevos puntos por bronce, de 0 a 1000. Solo en `draft`. Si no se envía, no cambia."
    )
    points_without_fight: PointsField | None = Field(
        default=None,
        description="Nuevos puntos por único inscrito sin llave, de 0 a 1000. Solo en `draft`. Si no se envía, no cambia.",
    )
    points_festival: PointsField | None = Field(
        default=None,
        description="Nuevos puntos por niño de Festival, de 0 a 1000. Solo en `draft`. Si no se envía, no cambia.",
    )
    matches_start_at: AwareDatetime | None = Field(
        default=None,
        description="Nueva hora de inicio de los combates, en ISO 8601 con zona horaria obligatoria (ej. "
        "`2027-05-10T09:00:00-04:00`); se guarda en UTC. Solo hasta iniciar el torneo (`draft`, `registration_open` o "
        "`weigh_in`; 409 en otro estado). Si no se envía, no cambia; `null` la borra.",
    )
    match_duration_minutes: int | None = Field(
        default=None,
        ge=1,
        le=60,
        description="Nueva duración de cada combate para la hora estimada, en minutos (de 1 a 60). Solo en `draft` "
        "(409 en otro estado). Si no se envía, no cambia.",
    )
    correction_window_minutes: int | None = Field(
        default=None,
        ge=1,
        le=240,
        description="Nuevo plazo para corregir un combate desde que se cargó su resultado, en minutos (de 1 a 240). "
        "Solo en `draft` (409 en otro estado). Si no se envía, no cambia.",
    )

    name: TournamentText | None = Field(default=None, description="Nuevo nombre. Si no se envía, no cambia.")
    date: datetime.date | None = Field(default=None, description="Nueva fecha (`YYYY-MM-DD`). Si no se envía, no cambia.")
    location: TournamentText | None = Field(default=None, description="Nuevo lugar. Si no se envía, no cambia.")
    registration_deadline: AwareDatetime | None = Field(
        default=None,
        description="Nueva fecha límite de inscripción, en ISO 8601 con zona horaria obligatoria (ej. "
        "`2027-11-26T18:00:00-04:00`); se guarda en UTC. Si no se envía, no cambia; `null` la borra. Ver las reglas "
        "en la operación.",
    )


class TournamentRead(TournamentBase, TournamentPoints, OrmRead):
    id: int = Field(description="Identificador del torneo.")
    status: TournamentStatus = Field(
        description="Estado actual del torneo. `weigh_in` se calcula al vencer la fecha límite de inscripción."
    )
    registration_deadline: StoredUtc | None = Field(
        description="Fecha límite de inscripción, siempre en UTC (ej. `2027-11-26T22:00:00Z`): el frontend la "
        "muestra en hora de Bolivia. Es nula mientras no se fije."
    )
    matches_start_at: StoredUtc | None = Field(
        default=None,
        description="Hora de inicio de los combates, en UTC: de ahí parte la hora estimada de cada combate. Es nula "
        "mientras no se fije (y entonces no hay hora estimada).",
    )
    match_duration_minutes: int = Field(
        default=10,
        description="Duración de cada combate para la hora estimada, en minutos. Por defecto 10. Los pases directos y "
        "los `walkover` duran 0.",
    )
    correction_window_minutes: int = Field(
        default=30,
        description="Minutos que tiene el admin para corregir un combate desde que se cargó su resultado. Por defecto 30.",
    )


class NotWeighedInRead(OrmRead):
    __doc__ = "Inscripción que no se presentó al pesaje: solo datos públicos, sin CI, fecha de nacimiento ni peso."

    registration_id: int = Field(description="Id de la inscripción.")
    athlete_id: int = Field(description="Id del atleta.")
    name: str = Field(description="Nombre del atleta.", examples=["Mateo Quispe Mamani"])
    club: str = Field(description="Nombre del club del atleta.", examples=["Dojang Central"])
    category_id: int = Field(description="Id de la categoría en la que estaba inscrito.")
    category_name: str = Field(description="Nombre completo de la categoría.", examples=["Principiantes · Cadete · Masculino · 37.1–41 kg"])


class TournamentStartRead(TournamentRead):
    not_weighed_in: list[NotWeighedInRead] = Field(
        description="Inscripciones que no se presentaron al pesaje (`pending`) y quedaron en `no_show` con este "
        "inicio, ordenadas por categoría y nombre. Vacía si todos se pesaron."
    )
