# Se usa "import datetime" (no "from datetime import date") porque un campo Pydantic llamado
# `date` con tipo `date` y valor por defecto se pisa a sí mismo: la asignación ocurre antes de
# que se evalúe la anotación.
import datetime
import math
import re
from typing import Annotated

from pydantic import AfterValidator, AwareDatetime, BeforeValidator, BaseModel, ConfigDict, Field, field_validator

from app.models import (
    USERNAME_LENGTH,
    Discipline,
    Gender,
    EMAIL_LENGTH,
    Grade,
    MatchPhase,
    MatchStatus,
    OutboxStatus,
    TeamRole,
    TournamentStatus,
    WeighInStatus,
    WinMethod,
)


# Postgres `Integer` (int4). SQLite doesn't enforce it, so a bigger number passed the tests and was a 500 in Postgres.
INT4_MAX = 2_147_483_647
Int4 = Annotated[int, Field(ge=-INT4_MAX - 1, le=INT4_MAX)]
Int4Id = Annotated[int, Field(ge=1, le=INT4_MAX)]


def as_utc(value):
    return value.replace(tzinfo=datetime.timezone.utc) if isinstance(value, datetime.datetime) and value.tzinfo is None else value


# Las fechas y horas se guardan sin zona (UTC): se devuelven con zona para que el cliente no tenga que adivinarla.
StoredUtc = Annotated[AwareDatetime, BeforeValidator(as_utc)]


class ErrorResponse(BaseModel):
    detail: str = Field(description="Mensaje del error, en español.", examples=["Club no encontrado"])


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


# Al menos un rol y sin repetir; la lista se guarda entera (reemplaza a la anterior).
TeamRoles = Annotated[list[TeamRole], Field(min_length=1, max_length=len(TeamRole))]


def _no_repeated_roles(value: list[TeamRole] | None) -> list[TeamRole] | None:
    if value is not None and len(set(value)) != len(value):
        raise ValueError("un rol no puede repetirse")
    return value


class TeamUserCreate(BaseModel):
    username: str = Field(
        min_length=1,
        max_length=USERNAME_LENGTH,
        description="Usuario con el que inicia sesión. No puede repetirse ni ser el del administrador del servidor.",
        examples=["mesa1"],
    )
    password: str = Field(min_length=8, max_length=128, description="Contraseña, de 8 caracteres o más. Se guarda con hash.")
    roles: TeamRoles = Field(description="Uno o más roles, sin repetir.", examples=[["inspector", "weigh_in"]])

    _check_roles = field_validator("roles")(_no_repeated_roles)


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

    _check_roles = field_validator("roles")(_no_repeated_roles)


class TeamUserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Identificador del usuario.")
    username: str = Field(description="Usuario con el que inicia sesión.")
    roles: list[TeamRole] = Field(description="Sus roles.")
    is_active: bool = Field(description="`false` si está desactivado (no se borran usuarios).")


class ClubBase(BaseModel):
    name: str = Field(max_length=120, description="Nombre del club. No puede repetirse.", examples=["Dojang Central"])


class ClubCreate(ClubBase):
    pass


class ClubUpdate(BaseModel):
    name: str | None = Field(
        default=None, max_length=120, description="Nuevo nombre. No puede repetirse. Si no se envía, no cambia."
    )


class ClubRead(ClubBase):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Identificador del club.")


CI_REGEX = r"[0-9]{5,9}(?:-[0-9A-Z]{2})?"


def normalize_ci(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip().upper()
    if not value:
        return None
    if not re.fullmatch(CI_REGEX, value):
        raise ValueError("el CI debe tener de 5 a 9 dígitos y, si corresponde, un complemento (ej. 1234567-1A)")
    return value


NormalizedCi = Annotated[str | None, AfterValidator(normalize_ci)]


def check_one_decimal(value: float | None) -> float | None:
    # Weight divisions go in tenths (48 → 48.1): a weight like 48.05 would fall between two divisions.
    # Infinity passes round() unchanged and then can't be serialized back to JSON (500).
    if value is not None and not (math.isfinite(value) and round(value, 1) == value):
        raise ValueError("el peso tiene que ser un número finito con un decimal como máximo")
    return value


# Only on input schemas: the *Read ones also validate what's already stored, which may predate this rule.
WeightKg = Annotated[float, AfterValidator(check_one_decimal)]


def check_four_decimals(value: float | None) -> float | None:
    if value is not None and not (math.isfinite(value) and round(value, 4) == value):
        raise ValueError("el puntaje tiene que ser un número finito con 4 decimales como máximo")
    return value


# Puntaje de poomsae (y sus mínimos de medalla): de 0 a 10, con hasta 4 decimales.
PoomsaeScoreValue = Annotated[float, Field(ge=0, le=10), AfterValidator(check_four_decimals)]


class AthleteBase(BaseModel):
    name: str = Field(max_length=120, description="Nombre completo del atleta.", examples=["Mateo Quispe Mamani"])
    ci: NormalizedCi = Field(
        default=None,
        description=(
            "Cédula de identidad, opcional (hay niños que todavía no tienen). Si se informa: de 5 a 9 "
            "dígitos y, si corresponde, un complemento de 2 caracteres separado por guion; sin lugar de "
            "expedición. Se guarda sin espacios y en mayúsculas, y no puede repetirse. Si no tiene, se omite, o se envía `null` o texto vacío (la respuesta devuelve `null`)."
        ),
        examples=["1234567", "1234567-1A"],
        json_schema_extra={"pattern": f"^{CI_REGEX}$"},
    )
    birth_date: datetime.date = Field(description="Fecha de nacimiento (`YYYY-MM-DD`).", examples=["2012-03-14"])
    gender: Gender = Field(description="Género del atleta. Debe coincidir con el de la categoría en que se inscribe.")
    grade: Grade = Field(description="Grado del atleta.", examples=["kup_6"])
    weight_kg: float = Field(description="Peso en kilogramos, con un decimal como máximo.", examples=[38.5])
    height_cm: int | None = Field(
        default=None,
        ge=50,
        le=250,
        description="Estatura en centímetros, opcional (de 50 a 250). No se usa para asignar categorías.",
        examples=[152],
    )
    club_id: Int4Id = Field(description="Id del club al que pertenece. El club debe existir.")


class AthleteCreate(AthleteBase):
    @field_validator("weight_kg")
    @classmethod
    def check_weight(cls, value: float) -> float:
        return check_one_decimal(value)


class AthleteUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120, description="Nuevo nombre. Si no se envía, no cambia.")
    ci: NormalizedCi = Field(
        default=None,
        description=(
            "Nuevo CI, con el mismo formato que al crear. Si no se envía, no cambia; `null` o texto vacío "
            "lo borra."
        ),
        json_schema_extra={"pattern": f"^{CI_REGEX}$"},
    )
    birth_date: datetime.date | None = Field(
        default=None,
        description="Nueva fecha de nacimiento (`YYYY-MM-DD`). Si no se envía, no cambia. Ver las reglas con inscripciones en la operación.",
    )
    gender: Gender | None = Field(
        default=None,
        description="Nuevo género. Si no se envía, no cambia. Ver las reglas con inscripciones en la operación.",
    )
    grade: Grade | None = Field(
        default=None,
        description="Nuevo grado. Si no se envía, no cambia. Ver las reglas con inscripciones en la operación.",
    )
    weight_kg: WeightKg | None = Field(
        default=None,
        description="Nuevo peso en kilogramos, con un decimal como máximo. Si no se envía, no cambia. Ver las reglas con inscripciones en la operación.",
    )
    height_cm: int | None = Field(
        default=None,
        ge=50,
        le=250,
        description="Nueva estatura en centímetros (de 50 a 250). Si no se envía, no cambia; `null` la borra.",
    )
    club_id: Int4Id | None = Field(
        default=None, description="Id del nuevo club, que debe existir. Si no se envía, no cambia."
    )


class AthleteRead(AthleteBase):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Identificador del atleta.")
    club: ClubRead = Field(description="Club al que pertenece el atleta.")
    account_id: int | None = Field(description="Cuenta que maneja al atleta. `null` si no tiene cuenta.")


class MovedRegistration(BaseModel):
    registration_id: int = Field(description="Inscripción que pasó a otra categoría.")
    category_id: int = Field(description="Categoría nueva, la del mismo torneo donde ahora encaja el atleta.")


class AthleteSavedRead(AthleteRead):
    similar_athlete_ids: list[int] = Field(
        description="Ids de atletas parecidos (mismo nombre sin tildes ni mayúsculas y misma fecha de nacimiento). "
        "Es solo un aviso: el atleta se guardó igual."
    )
    moved_registrations: list[MovedRegistration] = Field(
        default_factory=list,
        description="Inscripciones que pasaron solas a la categoría donde el atleta ahora encaja (pesaje vuelto a "
        "`pending` y sin pesos). Vacío si el cambio no sacó al atleta de ninguna.",
    )
    withdrawn_category_ids: list[int] = Field(
        default_factory=list,
        description="Categorías de las que se lo retiró porque no encaja en ninguna otra del torneo.",
    )


class AthleteAccountLink(BaseModel):
    account_id: Int4Id = Field(description="Id de la cuenta a la que se vincula el atleta. La cuenta debe existir.")


class AccountRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Identificador de la cuenta.")
    email: str = Field(max_length=EMAIL_LENGTH, description="Correo de la cuenta, tal como lo da Firebase.")
    name: str | None = Field(description="Nombre que dio la cuenta en Firebase. `null` si no dio ninguno.")
    is_active: bool = Field(description="`false` si el admin la desactivó (no se borran cuentas).")


class AccountUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool = Field(description="`false` desactiva la cuenta: su token deja de servir. `true` la reactiva.")


class TournamentBase(BaseModel):
    name: str = Field(max_length=150, description="Nombre del torneo.", examples=["Copa Cochabamba"])
    date: datetime.date = Field(description="Fecha del torneo (`YYYY-MM-DD`).", examples=["2026-11-15"])
    location: str = Field(max_length=150, description="Lugar donde se realiza.", examples=["Cochabamba, Bolivia"])


class TournamentCreate(TournamentBase):
    pass


# Puntos del ranking de clubes: se leen siempre, se cambian con `PATCH` solo en `draft` (no se piden al crear).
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

    name: str | None = Field(default=None, max_length=150, description="Nuevo nombre. Si no se envía, no cambia.")
    date: datetime.date | None = Field(default=None, description="Nueva fecha (`YYYY-MM-DD`). Si no se envía, no cambia.")
    location: str | None = Field(default=None, max_length=150, description="Nuevo lugar. Si no se envía, no cambia.")
    registration_deadline: AwareDatetime | None = Field(
        default=None,
        description="Nueva fecha límite de inscripción, en ISO 8601 con zona horaria obligatoria (ej. "
        "`2027-11-26T18:00:00-04:00`); se guarda en UTC. Si no se envía, no cambia; `null` la borra. Ver las reglas "
        "en la operación.",
    )


class TournamentRead(TournamentBase, TournamentPoints):
    model_config = ConfigDict(from_attributes=True)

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


class NotWeighedInRead(BaseModel):
    """Inscripción que no se presentó al pesaje: solo datos públicos, sin CI, fecha de nacimiento ni peso."""

    model_config = ConfigDict(from_attributes=True)

    registration_id: int = Field(description="Id de la inscripción.")
    athlete_id: int = Field(description="Id del atleta.")
    name: str = Field(description="Nombre del atleta.", examples=["Mateo Quispe Mamani"])
    club: str = Field(description="Nombre del club del atleta.", examples=["Dojang Central"])
    category_id: int = Field(description="Id de la categoría en la que estaba inscrito.")
    category_name: str = Field(description="Nombre completo de la categoría.", examples=["Principiantes · Cadete · Masculino · 37.1–41 kg"])


class PodiumAthleteRead(BaseModel):
    """Atleta de un podio, solo con datos públicos: sin CI, fecha de nacimiento ni peso."""

    id: int = Field(description="Id del atleta.")
    name: str = Field(description="Nombre del atleta.", examples=["Mateo Quispe Mamani"])
    club_id: int = Field(description="Id del club del atleta.")
    club_name: str = Field(description="Nombre del club del atleta.", examples=["Dojang Central"])


class CategoryPodiumRead(BaseModel):
    category_id: int = Field(description="Id de la categoría.")
    category_name: str = Field(
        description="Nombre completo de la categoría.", examples=["Principiantes · Cadete · Masculino · 37.1–41 kg"]
    )
    gold: PodiumAthleteRead | None = Field(description="Campeón de la categoría. Es nulo mientras no se define.")
    silver: PodiumAthleteRead | None = Field(
        description="Quien perdió la final; si su rival se retiró, quien se retiró conserva la plata. Si no llegó rival a "
        "la final, quien perdió con el campeón en su semifinal (peleando o porque se retiró). Es nulo mientras no se define o si no hubo nadie."
    )
    bronze: PodiumAthleteRead | None = Field(
        description="Único bronce: quien perdió peleando con el campeón en su semifinal, si no es la plata; si no, quien "
        "perdió peleando la otra semifinal; si nadie perdió peleando una semifinal, quien se retiró en una. Los descalificados "
        "no llevan medalla. Es "
        "nulo si no hay semifinal, no se define o no hay nadie que cumpla."
    )
    without_fight: bool = Field(
        description="`true` si el oro es el único inscrito habilitado de una categoría sin llave, o el campeón de una "
        "llave cuyas victorias fueron todas pases directos o walkovers automáticos (ni peleó ni ganó por retiro). "
        "Define quién es candidato a exhibición."
    )


class ClubRankingRead(BaseModel):
    club_id: int = Field(description="Id del club.")
    club_name: str = Field(description="Nombre del club.", examples=["Dojang Central"])
    points: int = Field(description="Puntos del club, con la tabla de puntos del torneo (`points_*`).")
    gold: int = Field(description="Oros del club: campeones de una llave, aunque hayan ganado por descalificados.")
    silver: int = Field(description="Platas del club.")
    bronze: int = Field(description="Bronces del club.")
    without_fight: int = Field(description="Únicos inscritos del club en una categoría sin llave (no cuentan como oro).")
    festival: int = Field(description="Niños del club inscritos en categorías Festival.")


class ExhibitionCandidateRead(PodiumAthleteRead):
    category_id: int = Field(description="Id de la categoría en la que el atleta es campeón sin pelea.")
    category_name: str = Field(description="Nombre completo de esa categoría.")
    exhibition_brackets: int = Field(description="En cuántas llaves de exhibición del torneo está el atleta.")


class ExhibitionBracketCreate(BaseModel):
    athlete_ids: list[Int4Id] = Field(
        min_length=2,
        description="Ids de los atletas de la llave: 2 o más, sin repetir. Todos tienen que ser campeones sin pelea del torneo.",
    )
    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=60,
        description="Nombre de la llave. Si no se envía, es «Exhibición N» (N: las llaves de exhibición del torneo más una).",
        examples=["Exhibición 1"],
    )
    area_id: Int4Id | None = Field(
        default=None,
        description="Área a cuya cola van los combates de la llave, al final. Si no se envía, al final del área con "
        "menos combates pendientes.",
    )

    @field_validator("athlete_ids")
    @classmethod
    def check_no_repeated_athletes(cls, value: list[int]) -> list[int]:
        if len(set(value)) != len(value):
            raise ValueError("Un atleta no puede repetirse en la llave")
        return value


class TournamentStartRead(TournamentRead):
    not_weighed_in: list[NotWeighedInRead] = Field(
        description="Inscripciones que no se presentaron al pesaje (`pending`) y quedaron en `no_show` con este "
        "inicio, ordenadas por categoría y nombre. Vacía si todos se pesaron."
    )


class CategoryBase(BaseModel):
    tournament_id: Int4Id = Field(description="Id del torneo al que pertenece la categoría. El torneo debe existir.")
    discipline: Discipline = Field(
        default=Discipline.SPARRING,
        description="Modalidad: `sparring` (combate, el valor por defecto) o `poomsae` (formas).",
    )
    gender: Gender = Field(description="Género de la categoría. Solo se inscriben atletas del mismo género.")
    age_label: str = Field(max_length=60, description="Nombre del rango de edad.", examples=["Cadete"])
    min_age: Int4 = Field(description="Edad mínima, en años.", examples=[12])
    max_age: Int4 | None = Field(
        default=None, description="Edad máxima, en años. Si es nulo, no hay tope.", examples=[14]
    )
    weight_label: str = Field(
        max_length=60,
        description="Nombre de la división de peso.",
        examples=["48.1–55 kg"],
    )
    min_weight: float | None = Field(
        default=None,
        description="Peso mínimo en kg, con un decimal como máximo. Si se define, no se inscriben atletas más livianos.",
    )
    max_weight: float | None = Field(
        default=None,
        description="Peso máximo en kg, con un decimal como máximo. Si se define, no se inscriben atletas más pesados.",
        examples=[45],
    )
    rounds_to_win: Int4 = Field(
        default=2,
        description="Rounds que hay que ganar para ganar un combate (2 equivale a un combate al mejor de 3).",
    )


class CategoryRead(CategoryBase):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Identificador de la categoría.")
    grade_group_id: int | None = Field(
        description="Id del grupo de grado de la categoría. Es nulo en Festival."
    )
    grade_group_name: str | None = Field(
        description="Nombre del grupo de grado (por ejemplo `Novatos`). Es nulo en Festival.",
        examples=["Novatos"],
    )
    name: str = Field(
        description="Nombre completo de la categoría, listo para mostrar: grupo de grado, edad, género y peso, "
        "separados por ` · `. Distingue categorías que solo difieren en el grupo de grado.",
        examples=["Principiantes · Cadete · Masculino · 37.1–41 kg"],
    )
    has_bracket: bool = Field(
        description="Si la categoría ya tiene la llave generada. Mientras es `false`, lo que se muestra al público es "
        "la lista de inscritos (`GET /categories/{id}/registrants`)."
    )
    is_festival: bool = Field(
        description="Si es de Festival: no se pesa ni tiene llave, y lo que se muestra es la lista de inscritos "
        "(`GET /categories/{id}/registrants`)."
    )
    area_id: int | None = Field(
        default=None,
        description="Id del área donde pelea la categoría entera. Es nulo mientras el admin no la asigna; al iniciar el "
        "torneo, las que no tienen área reciben una.",
    )


class GradeGroupRead(BaseModel):
    id: int = Field(description="Identificador del grupo de grado. Se conserva al editar la estructura.")
    name: str = Field(description="Nombre del grupo.", examples=["Novatos"])
    from_grade: Grade = Field(description="Primer grado del grupo.")
    to_grade: Grade = Field(
        description="Último grado del grupo: el anterior al primero del grupo siguiente (el último grupo llega hasta "
        "`dan`)."
    )
    poomsae_min_gold: float | None = Field(
        description="Puntaje mínimo de poomsae para que el único inscrito de una categoría del grupo lleve oro. Nulo: "
        "sin mínimo."
    )
    poomsae_min_silver: float | None = Field(description="Igual que `poomsae_min_gold`, para la plata.")
    poomsae_min_bronze: float | None = Field(
        description="Igual que `poomsae_min_gold`, para el bronce. Por debajo, el único inscrito no lleva medalla."
    )


class WeightLimitsRead(BaseModel):
    male: list[float] = Field(
        description="Límites superiores de las divisiones de peso masculinas, en kg y de menor a mayor. Cada división "
        "va desde el límite anterior + 0,1 hasta el suyo, y la última es «más de» el último límite.",
        examples=[[48, 55, 63, 73]],
    )
    female: list[float] = Field(description="Igual que `male`, para las divisiones femeninas.", examples=[[44, 49, 55, 63]])


class AgeDivisionRead(BaseModel):
    id: int = Field(description="Identificador de la división de edad. Se conserva al editar la estructura.")
    name: str = Field(description="Nombre de la división.", examples=["Junior"])
    from_age: int = Field(
        description="Edad mínima. La edad se cuenta por año de nacimiento: año del torneo menos año de nacimiento.",
        examples=[15],
    )
    to_age: int | None = Field(
        description="Edad máxima: la anterior a la mínima de la división siguiente. Es nula en la última (sin tope).",
        examples=[17],
    )
    has_weight_divisions: bool = Field(
        description="Si se divide por peso. Si es `false` (por ejemplo Festival), hay una sola categoría por grupo y "
        "género, sin importar el peso."
    )
    weight_limits: WeightLimitsRead = Field(description="Divisiones de peso por género (vacías si no se divide por peso).")


class CategoryStructureRead(BaseModel):
    """Estructura de categorías de un torneo: sus categorías son todas las combinaciones de grupo de grado, género,
    división de edad y división de peso."""

    grade_groups: list[GradeGroupRead] = Field(
        description="Grupos de grado, de menor a mayor. Entre todos cubren cada grado exactamente una vez."
    )
    age_divisions: list[AgeDivisionRead] = Field(
        description="Divisiones de edad, de menor a mayor. Entre todas cubren cada edad exactamente una vez."
    )


class GradeGroupInput(BaseModel):
    id: int | None = Field(
        default=None,
        description="Id de un grupo que ya existe, para conservarlo (y sus categorías). Sin id, se crea uno nuevo; los "
        "grupos que no se envían se borran, salvo el último, que no se puede quitar.",
    )
    name: str = Field(max_length=60, description="Nombre del grupo, hasta 60 caracteres. No puede repetirse.", examples=["Novatos"])
    from_grade: Grade = Field(
        description="Primer grado del grupo. El primer grupo empieza en `kup_10` y cada uno empieza después del anterior."
    )
    poomsae_min_gold: PoomsaeScoreValue | None = Field(
        default=None,
        description="Puntaje mínimo de poomsae para que el único inscrito de una categoría del grupo lleve oro: de 0 a 10, "
        "con hasta 4 decimales. Nulo o sin enviar: sin mínimo. Oro, plata y bronce no pueden ir de menor a mayor.",
        examples=[7.5],
    )
    poomsae_min_silver: PoomsaeScoreValue | None = Field(
        default=None, description="Igual que `poomsae_min_gold`, para la plata.", examples=[7.0]
    )
    poomsae_min_bronze: PoomsaeScoreValue | None = Field(
        default=None, description="Igual que `poomsae_min_gold`, para el bronce.", examples=[6.5]
    )


class WeightLimitsInput(BaseModel):
    male: list[WeightKg] = Field(
        max_length=30,
        description="Límites superiores masculinos en kg (con un decimal como máximo), de menor a mayor, sin repetir y "
        "hasta 30. Vacía: una sola división "
        "con todos los pesos.",
        examples=[[48, 55, 63, 73]],
    )
    female: list[WeightKg] = Field(
        max_length=30, description="Igual que `male`, para las divisiones femeninas.", examples=[[44, 49, 55, 63]]
    )


class AgeDivisionInput(BaseModel):
    id: int | None = Field(
        default=None,
        description="Id de una división que ya existe, para conservarla (y sus categorías). Sin id, se crea una nueva; las "
        "que no se envían se borran.",
    )
    name: str = Field(
        max_length=60,
        description="Nombre de la división, hasta 60 caracteres. No puede repetirse ni llamarse Festival.",
        examples=["Junior"],
    )
    from_age: int = Field(
        le=120,
        description="Edad mínima (por año de nacimiento), hasta 120. La primera división empieza en 10, justo después "
        "de Festival, y cada una empieza después de la anterior.",
        examples=[15],
    )
    weight_limits: WeightLimitsInput = Field(description="Divisiones de peso por género.")


class CategoryStructureUpdate(BaseModel):
    """Estructura completa de categorías de un torneo, sin Festival (que es fijo y no se envía)."""

    grade_groups: list[GradeGroupInput] = Field(description="Grupos de grado, de menor a mayor.")
    age_divisions: list[AgeDivisionInput] = Field(description="Divisiones de edad después de Festival, de menor a mayor.")


class CategoryPreview(BaseModel):
    discipline: Discipline = Field(description="Modalidad de la categoría.")
    grade_group_name: str | None = Field(description="Grupo de grado. Es nulo en Festival, que no se divide por grado.")
    gender: Gender = Field(description="Género de la categoría.")
    age_label: str = Field(description="División de edad.", examples=["Junior"])
    weight_label: str = Field(description="División de peso.", examples=["48.1–55 kg"])


class CategoryStructureResult(CategoryStructureRead):
    categories: list[CategoryPreview] = Field(
        description="Las categorías que corresponden a la estructura (con `validate_only=true`, las que quedarían)."
    )


class RegistrantRead(BaseModel):
    """Inscrito de una categoría, solo con datos públicos: sin CI, fecha de nacimiento ni peso (solo el estado del pesaje)."""

    model_config = ConfigDict(from_attributes=True)

    athlete_id: int = Field(description="Id del atleta.")
    name: str = Field(description="Nombre del atleta.", examples=["Mateo Quispe Mamani"])
    club: str = Field(description="Nombre del club del atleta.", examples=["Dojang Central"])
    weigh_in_status: WeighInStatus = Field(
        description="Estado del pesaje de la inscripción, nunca los kilos. Mientras se decide un pesaje que no entró "
        "(`failed_first`, `second_allowed`) se muestra `pending`: en público solo se ve el resultado."
    )


class RoundScoreCreate(BaseModel):
    round_number: Int4Id = Field(
        description="Número del round que se está cargando: el siguiente al último guardado (1 si no hay ninguno).",
        examples=[1],
    )
    red_points: Int4 = Field(description="Puntos del lado rojo en este round.", examples=[12])
    blue_points: Int4 = Field(description="Puntos del lado azul en este round.", examples=[5])


class ForfeitCreate(BaseModel):
    athlete_id: Int4Id = Field(
        description="Id del atleta que no se presenta al combate: tiene que ser uno de sus dos lados.", examples=[12]
    )
    win_method: WinMethod = Field(
        default=WinMethod.WITHDRAWAL,
        description="Motivo: `withdrawal` (por defecto: no se presentó, se lesionó o abandonó) o `disqualification` "
        "(lo marca la mesa). `points` no se admite (422).",
    )

    @field_validator("win_method")
    @classmethod
    def _not_points(cls, value: WinMethod) -> WinMethod:
        if value == WinMethod.POINTS:
            raise ValueError("Un retiro o una descalificación no es una victoria por puntos")
        return value


class RoundScoreRead(RoundScoreCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Identificador del resultado del round.")
    match_id: int = Field(description="Id del combate al que pertenece el round.")
    round_number: int = Field(
        description="Número del round dentro del combate, desde 1.",
        examples=[1],
    )
    round_winner_id: int | None = Field(description="Atleta que ganó el round: el del lado con más puntos.")


class MatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Identificador del combate.")
    round_number: int = Field(
        description="Ronda de la llave a la que pertenece el combate: 1 es la primera y la última es la final."
    )
    slot: int = Field(description="Posición del combate dentro de su ronda, desde 0, de arriba hacia abajo.")
    athlete_red_id: int | None = Field(
        description="Id del atleta del lado rojo. Es nulo si todavía no se definió (espera a un combate anterior) "
        "o si el combate es un pase directo y este lado queda vacío."
    )
    athlete_red_name: str | None = Field(default=None, description="Nombre del atleta del lado rojo.")
    athlete_blue_id: int | None = Field(
        description="Id del atleta del lado azul. Es nulo si todavía no se definió o si es un pase directo."
    )
    athlete_blue_name: str | None = Field(default=None, description="Nombre del atleta del lado azul.")
    athlete_red_disqualified: bool = Field(
        default=False,
        description="`true` si el atleta del lado rojo está descalificado (por peso o por no presentarse al pesaje). "
        "Es `false` si el lado está vacío.",
    )
    athlete_blue_disqualified: bool = Field(
        default=False,
        description="`true` si el atleta del lado azul está descalificado (por peso o por no presentarse al pesaje). "
        "Es `false` si el lado está vacío.",
    )
    winner_id: int | None = Field(
        description="Id del ganador del combate. Es nulo mientras no termine; en un pase directo, es el atleta que pasa."
    )
    winner_name: str | None = Field(default=None, description="Nombre del ganador del combate.")
    next_match_id: int | None = Field(
        description="Id del combate de la siguiente ronda al que avanza el ganador. Es nulo en la final."
    )
    forfeited_athlete_id: int | None = Field(
        default=None,
        description="Id del atleta que se fue del combate (no se presentó, se lesionó, abandonó o lo descalificó la mesa), "
        "registrado con `POST /matches/{id}/forfeit`. Es nulo salvo en un `walkover` por retiro y en un `finished` por "
        "abandono con rounds cargados; en un `walkover` automático (rival descalificado o sin rival) también es nulo.",
    )
    status: MatchStatus = Field(
        description="Estado del combate: `pending` (por jugar o esperando a sus atletas), `bye` (pase directo), "
        "`finished` (jugado), `walkover` (ganado sin pelear: el rival está descalificado, no tiene atleta o no se "
        "presentó; el ganador avanza) o `no_contest` (sin combate: nadie para pelear, no hay ganador y nadie avanza)."
    )
    round_scores: list[RoundScoreRead] = Field(description="Resultado de cada round cargado, en orden.")
    area_id: int | None = Field(
        default=None,
        description="Id del área donde se pelea. Es nulo en los pases directos y en los combates que no entraron a la "
        "cola (los que ya nacieron terminados).",
    )
    queue_position: int | None = Field(
        default=None,
        description="Número del combate en la cola de su área, desde 1. Es nulo sin área.",
    )
    phase: MatchPhase | None = Field(
        default=None,
        description="Fase en la cola: `pending`, `called` (llamado a la mesa de inspección) o `ready` (los dos lados "
        "inspeccionados). «En combate» es `status` `pending` con rounds. Es nula en un combate terminado (cualquier "
        "otro `status`): la fase solo tiene sentido mientras no terminó.",
    )
    red_inspected: bool = Field(default=False, description="Si el lado rojo ya pasó la mesa de inspección.")
    blue_inspected: bool = Field(default=False, description="Si el lado azul ya pasó la mesa de inspección.")
    finished_at: StoredUtc | None = Field(
        default=None,
        description="Hora real de fin, en UTC: al cargar el round que decidió el combate o el retiro. Es nula mientras "
        "no termina y en los pases directos, `walkover` automáticos y `no_contest`.",
    )
    win_method: WinMethod | None = Field(
        default=None,
        description="Motivo de la victoria: `points`, `withdrawal` (el rival no se presentó, se lesionó o abandonó) o "
        "`disqualification` (lo marca la mesa). Es nulo mientras no termina y en los pases directos, `walkover` "
        "automáticos y `no_contest`.",
    )


class ScheduledMatchRead(MatchRead):
    """Combate de la cola con lo que hace falta para mostrarlo solo: llave, clubes, área y hora estimada. Sin datos
    sensibles (es público)."""

    bracket_id: int = Field(description="Id de la llave del combate.")
    category_id: int | None = Field(description="Id de la categoría. Es nulo en un combate de exhibición.")
    bracket_name: str = Field(
        description="Nombre de la categoría (su `name`) o de la llave de exhibición.",
        examples=["Principiantes · Cadete · Masculino · 37.1–41 kg"],
    )
    bracket_rounds: int = Field(
        description="Cantidad de rondas de la llave: el combate es la final si `round_number` es igual a esto, la "
        "semifinal si es uno menos."
    )
    rounds_to_win: int = Field(description="Rounds que hay que ganar para ganar el combate.")
    athlete_red_club_name: str | None = Field(default=None, description="Club del atleta del lado rojo.")
    athlete_blue_club_name: str | None = Field(default=None, description="Club del atleta del lado azul.")
    area_name: str | None = Field(default=None, description="Nombre del área. Es nulo sin área.")
    area_color: str | None = Field(default=None, description="Color del área, `#RRGGBB`. Es nulo sin área.")
    estimated_start_at: AwareDatetime | None = Field(
        default=None,
        description="Hora estimada de inicio, en UTC, calculada al leer: la hora real de fin del último combate "
        "terminado del área (o la hora de inicio de los combates si no hay) más la duración de cada combate no "
        "terminado que va antes en la cola. Es nula sin hora de inicio de los combates, sin área o si ya terminó.",
    )


HEX_COLOR_REGEX = r"^#[0-9A-Fa-f]{6}$"


class AreaBase(BaseModel):
    name: str = Field(
        min_length=1, max_length=60, description="Nombre del área. No puede repetirse en el torneo.", examples=["Área 1"]
    )
    color: str = Field(
        pattern=HEX_COLOR_REGEX,
        description="Color con que se muestra el área en la pantalla pública, en hexadecimal `#RRGGBB`.",
        examples=["#1E88E5"],
    )


class AreaCreate(AreaBase):
    pass


class AreaUpdate(BaseModel):
    name: str | None = Field(
        default=None, min_length=1, max_length=60, description="Nuevo nombre. No puede repetirse. Si no se envía, no cambia."
    )
    color: str | None = Field(
        default=None, pattern=HEX_COLOR_REGEX, description="Nuevo color `#RRGGBB`. Si no se envía, no cambia."
    )


class AreaRead(AreaBase):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Identificador del área.")
    tournament_id: int = Field(description="Id del torneo al que pertenece el área.")


class CategoryAreaAssignment(BaseModel):
    """Asigna un área a muchas categorías del torneo a la vez: las de `category_ids`, o las que cumplen todos los
    filtros enviados (`age_division_id`, `gender`, `discipline`)."""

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

    @field_validator("match_ids")
    @classmethod
    def _no_repeated_matches(cls, value: list[int]) -> list[int]:
        if len(set(value)) != len(value):
            raise ValueError("un combate no puede repetirse en la cola")
        return value


class MatchMove(BaseModel):
    area_id: Int4Id = Field(description="Id del área de destino, del mismo torneo. El combate va al final de su cola.")


class MatchInspectionUpdate(BaseModel):
    red_inspected: bool | None = Field(
        default=None, description="Marca (o desmarca) al lado rojo como inspeccionado. Si no se envía, no cambia."
    )
    blue_inspected: bool | None = Field(
        default=None, description="Marca (o desmarca) al lado azul como inspeccionado. Si no se envía, no cambia."
    )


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


class BracketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Identificador de la llave.")
    category_id: int | None = Field(
        description="Id de la categoría a la que pertenece la llave. Es nulo en una llave de exhibición."
    )
    tournament_id: int = Field(description="Id del torneo al que pertenece la llave.")
    name: str | None = Field(description="Nombre de la llave. Solo lo tienen las de exhibición; en las de categoría es nulo.")
    size: int = Field(
        description="Cantidad de lugares de la llave: la potencia de 2 igual o mayor al número de inscritos. "
        "Los lugares que sobran se resuelven con pases directos.",
        examples=[8],
    )
    generated_at: datetime.datetime = Field(description="Fecha y hora (UTC) en que se sorteó la llave.")
    matches: list[MatchRead] = Field(description="Todos los combates de todas las rondas.")


class RegistrationBase(BaseModel):
    athlete_id: Int4Id = Field(description="Id del atleta que se inscribe. El atleta debe existir.")
    category_id: Int4Id = Field(description="Id de la categoría en la que se inscribe. La categoría debe existir.")


class RegistrationCreate(RegistrationBase):
    pass


class RegistrationCategoryUpdate(BaseModel):
    category_id: Int4Id = Field(description="Id de la categoría a la que se pasa la inscripción (del mismo torneo).")


class RegistrationRead(RegistrationBase):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Identificador de la inscripción.")
    athlete: AthleteRead = Field(description="Datos del atleta inscrito.")
    category: CategoryRead = Field(description="Datos de la categoría.")
    weigh_in_status: WeighInStatus = Field(description="Estado del pesaje de la inscripción.")
    first_weight_kg: float | None = Field(description="Peso del primer pesaje en kg. `null` si todavía no se pesó.")
    second_weight_kg: float | None = Field(description="Peso del segundo pesaje en kg. `null` si no hubo segundo pesaje.")
    registered_by_account_id: int | None = Field(
        description="Cuenta que hizo la inscripción. `null` si la hizo el organizador."
    )


class RegistrationCategoryUpdate(BaseModel):
    category_id: Int4Id = Field(description="Id de la nueva categoría, del mismo torneo.")


class PoomsaeScoreCreate(BaseModel):
    score: PoomsaeScoreValue = Field(
        description="Puntaje final del competidor, ya promediado por los pulsadores: de 0 a 10, con hasta 4 decimales. No "
        "puede repetir el de otro competidor de la categoría: va el que salió del desempate.",
        examples=[7.835],
    )


class PoomsaeScoreRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    registration_id: int = Field(description="Id de la inscripción.")
    score: float = Field(description="Puntaje final, con hasta 4 decimales.", examples=[7.835])
    recorded_by: str = Field(description="Quién lo cargó (la carga original; las correcciones van en `corrections`).")
    recorded_at: StoredUtc = Field(
        description="Cuándo se cargó, en UTC. El plazo para corregir (`correction_window_minutes`) corre desde acá."
    )
    corrections: list["PoomsaeScoreCorrectionRead"] = Field(description="Correcciones de la inscripción, la más vieja primero.")


class PoomsaeScoreCorrectionCreate(BaseModel):
    score: PoomsaeScoreValue | None = Field(
        description="Puntaje corregido, con las mismas reglas que al cargar. `null` lo borra (lo cargado al competidor "
        "equivocado): la mesa lo puede volver a cargar.",
        examples=[7.9],
    )


class PoomsaeScoreCorrectionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    corrected_by: str = Field(description="Usuario que corrigió.")
    corrected_at: StoredUtc = Field(description="Cuándo, en UTC.")
    previous_score: float = Field(description="El puntaje de justo antes de esta corrección.", examples=[7.835])


class PoomsaeRankingEntryRead(BaseModel):
    """Fila de la clasificación de una categoría de poomsae, solo con datos públicos: sin CI, fecha de nacimiento ni peso."""

    registration_id: int = Field(description="Id de la inscripción.")
    athlete_id: int = Field(description="Id del atleta.")
    name: str = Field(description="Nombre del atleta.", examples=["Mateo Quispe Mamani"])
    club_name: str = Field(description="Nombre del club del atleta.", examples=["Dojang Central"])
    score: float | None = Field(description="Puntaje final. Nulo mientras no se carga.", examples=[7.835])
    place: int | None = Field(description="Lugar por puntaje, de mayor a menor, desde 1. Nulo sin puntaje.", examples=[1])


class CorrectedRound(BaseModel):
    red_points: Int4 = Field(description="Puntos del lado rojo en el round.", examples=[8])
    blue_points: Int4 = Field(description="Puntos del lado azul en el round.", examples=[5])


class MatchCorrectionCreate(BaseModel):
    """Resultado nuevo y completo de un combate ya cargado: reemplaza al anterior."""

    round_scores: list[CorrectedRound] = Field(
        max_length=20, description="Todos los rounds, en orden (se numeran desde 1). Ninguno puede empatar."
    )
    win_method: WinMethod = Field(
        default=WinMethod.POINTS,
        description="`points`: el ganador sale de los rounds. `withdrawal` o `disqualification`: el ganador es "
        "`winner_id` y los rounds pueden ser menos (incluso ninguno).",
    )
    winner_id: Int4Id | None = Field(
        default=None,
        description="Ganador, uno de los dos lados. Obligatorio salvo con `points`; con `points`, si se envía, tiene que "
        "coincidir con el que sale de los rounds.",
    )


class MatchResultSnapshot(BaseModel):
    status: MatchStatus = Field(description="Estado del combate.")
    winner_id: int | None = Field(description="Ganador.")
    win_method: WinMethod | None = Field(description="Motivo de la victoria.")
    forfeited_athlete_id: int | None = Field(description="Quien se retiró, abandonó o fue descalificado por la mesa (`walkover` por retiro, o `finished` por abandono con rounds).")
    round_scores: list[RoundScoreCreate] = Field(description="Rounds, en orden.")


class MatchCorrectionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Identificador de la corrección.")
    match_id: int = Field(description="Id del combate corregido.")
    corrected_by: str = Field(description="Usuario que corrigió.")
    corrected_at: StoredUtc = Field(description="Cuándo, en UTC.")
    previous: MatchResultSnapshot = Field(description="El resultado de justo antes de esta corrección.")


class AwardPlaceRead(BaseModel):
    """Lugar de un competidor para la premiación. Sin CI, fecha de nacimiento ni peso."""

    registration_id: int = Field(description="Id de la inscripción.")
    athlete_id: int = Field(description="Id del atleta.")
    athlete_name: str = Field(description="Nombre del atleta.")
    club_name: str = Field(description="Club del atleta.")
    category_id: int = Field(description="Id de la categoría.")
    category_name: str = Field(description="Nombre de la categoría.")
    place_min: int | None = Field(
        description="Mejor lugar posible: 1, 2, 3… Nulo mientras sigue compitiendo, si quedó descalificado en el pesaje "
        "o en Festival.",
        examples=[5],
    )
    place_max: int | None = Field(
        description="Peor lugar posible: igual a `place_min` si el lugar es único; en un rango como 5–8, `place_min` 5 "
        "y `place_max` 8.",
        examples=[8],
    )
    award_delivered: bool = Field(description="Si ya recibió lo suyo (medalla o certificado).")
    award_delivered_at: StoredUtc | None = Field(description="Cuándo se marcó entregado, en UTC.")
    award_delivered_by: str | None = Field(description="Quién lo marcó entregado.")


class ScoresheetRead(BaseModel):
    """Datos para imprimir el acta de una categoría: la API no genera el documento."""

    tournament_name: str = Field(description="Nombre del torneo.")
    tournament_date: datetime.date = Field(description="Fecha del torneo.")
    tournament_location: str = Field(description="Lugar del torneo.")
    category_id: int = Field(description="Id de la categoría.")
    category_name: str = Field(description="Nombre de la categoría.")
    area_name: str | None = Field(description="Área donde pelea la categoría. Nula sin área.")
    matches: list[ScheduledMatchRead] = Field(
        description="Combates de la llave por ronda y posición, con rounds, ganador y motivo. Vacía sin llave."
    )
    places: list[AwardPlaceRead] = Field(description="Lugar de cada inscrito, como en la premiación.")


class WeighInCreate(BaseModel):
    weight_kg: WeightKg = Field(
        gt=0, description="Peso medido en la balanza, en kilogramos, con un decimal como máximo.", examples=[48.3]
    )


class OutboxEmailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Identificador del correo.")
    tournament_id: int = Field(description="Torneo cuyo cierre de inscripciones lo generó.")
    account_id: int | None = Field(description="Cuenta destinataria. `null` en la copia del organizador.")
    to_email: str = Field(description="Destinatario.")
    subject: str = Field(description="Asunto.")
    body: str = Field(description="Cuerpo, en texto plano.")
    status: OutboxStatus = Field(description="Estado del envío.")
    attempts: int = Field(description="Intentos de envío con Brevo.")
    last_error: str | None = Field(description="Error del último intento fallido. `null` si no falló.")
    created_at: StoredUtc = Field(description="Cuándo se armó.")
    sent_at: StoredUtc | None = Field(description="Cuándo salió. `null` si no salió.")
