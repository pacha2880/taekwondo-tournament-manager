import enum
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Enum, Float, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, false, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app import clock
from app.database import Base


class TournamentStatus(str, enum.Enum):
    """Estado del torneo. El ciclo avanza en un solo sentido, sin volver atrás: `draft` (en preparación: se edita la
    estructura de categorías y la fecha límite de inscripción), `registration_open` (inscripciones abiertas hasta la
    fecha límite), `weigh_in` (pesaje: las inscripciones ya cerraron; se llega al vencer la fecha límite o con
    `close-registration`), `in_progress` (en curso: las llaves ya están sorteadas y se cargan resultados) y `finished`
    (finalizado)."""

    DRAFT = "draft"
    REGISTRATION_OPEN = "registration_open"
    WEIGH_IN = "weigh_in"
    IN_PROGRESS = "in_progress"
    FINISHED = "finished"


# Cada modalidad tiene su propio modelo de resultado: `Match`/`RoundScore` son de combate, `PoomsaeScore` de poomsae
# (ver docs/DECISIONS.md). Rompimiento se agregaría acá con el suyo. La docstring de abajo es la que ve quien lee /docs.
class Discipline(str, enum.Enum):
    """Modalidad de la categoría: `sparring` (combate, con llave) o `poomsae` (formas: una lista ordenada por
    puntaje, sin peso)."""

    SPARRING = "sparring"
    POOMSAE = "poomsae"


class Gender(str, enum.Enum):
    """Género: `male` (masculino) o `female` (femenino)."""

    MALE = "male"
    FEMALE = "female"


class Grade(str, enum.Enum):
    """Grado del atleta, de menor a mayor: `kup_10` (10mo Kup, cinturón blanco) … `kup_1` (1er Kup, negro-rojo) y
    `dan` (cinturón negro)."""

    KUP_10 = "kup_10"
    KUP_9 = "kup_9"
    KUP_8 = "kup_8"
    KUP_7 = "kup_7"
    KUP_6 = "kup_6"
    KUP_5 = "kup_5"
    KUP_4 = "kup_4"
    KUP_3 = "kup_3"
    KUP_2 = "kup_2"
    KUP_1 = "kup_1"
    DAN = "dan"


class MatchStatus(str, enum.Enum):
    """Estado del combate: `pending` (pendiente: por jugar o esperando a sus atletas), `bye` (pase directo:
    el atleta avanza sin pelear), `finished` (terminado: ya tiene ganador; también por abandono con rounds cargados, con `Match.forfeited_athlete_id`
    del que se fue), `walkover` (ganado sin pelear: un lado
    quedó descalificado, su rival vino de un combate sin ganador, o el rival no se presentó y el admin registró su
    retiro, en cuyo caso `Match.forfeited_athlete_id` dice quién; gana el otro y avanza) y `no_contest` (sin
    combate: los dos lados quedaron descalificados o sin atleta; no hay ganador y nadie avanza)."""

    PENDING = "pending"
    BYE = "bye"
    FINISHED = "finished"
    WALKOVER = "walkover"
    NO_CONTEST = "no_contest"


class MatchPhase(str, enum.Enum):
    """Fase del combate en la cola de su área, aparte de `status`: `pending` (en la cola), `called` (llamado a la mesa
    de inspección) y `ready` (listo: los dos lados inspeccionados; se cumple solo, nadie lo marca). «En combate» (tiene
    rounds y sigue `pending`) y «terminado» (cualquier otro `status`) no son fases: salen de `status` y los rounds; un
    combate terminado no tiene fase."""

    PENDING = "pending"
    CALLED = "called"
    READY = "ready"


class WinMethod(str, enum.Enum):
    """Motivo de la victoria: `points` (por puntos: el round que decide el combate), `withdrawal` (retiro: el rival no
    se presentó, se lesionó o abandonó) o `disqualification` (descalificación del rival, la marca la mesa)."""

    POINTS = "points"
    WITHDRAWAL = "withdrawal"
    DISQUALIFICATION = "disqualification"


class TeamRole(str, enum.Enum):
    """Rol de un usuario del equipo del evento: `admin` (todo), `control_table` (mesa de control: llama a los atletas y
    carga rounds y retiros, en cualquier área), `inspector` (mesa de inspección), `weigh_in` (pesaje) y `awards`
    (premiación). Un usuario puede tener varios."""

    ADMIN = "admin"
    CONTROL_TABLE = "control_table"
    INSPECTOR = "inspector"
    WEIGH_IN = "weigh_in"
    AWARDS = "awards"


class OutboxStatus(str, enum.Enum):
    """Estado de un correo de la bandeja: `pending` (por enviar con Brevo), `sent` (enviado), `failed` (Brevo falló en
    todos los intentos) y `held` (retenido: no había clave de Brevo al armarlo; queda en la bandeja sin enviarse)."""

    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
    HELD = "held"


# Largo máximo de una dirección de correo (RFC 5321).
EMAIL_LENGTH = 254

# Puntaje de poomsae y sus mínimos de medalla: hasta 4 decimales (por ejemplo 7.8350), de 0 a 10.
PoomsaeScoreColumn = Numeric(6, 4, asdecimal=False)

# Largo de un `username` y de las columnas «quién», que guardan el del admin del `.env` (sin fila en `team_users`) o
# el de un usuario del equipo.
USERNAME_LENGTH = 60

# Combates que ya no cambian: los que no se pelean y los jugados.
FINAL_MATCH_STATUSES = (MatchStatus.BYE, MatchStatus.FINISHED, MatchStatus.WALKOVER, MatchStatus.NO_CONTEST)


class WeighInStatus(str, enum.Enum):
    """Estado del pesaje de una inscripción: `pending` (sin pesar), `failed_first` (no entró en el peso de su categoría
    en el primer pesaje; espera la decisión del pesaje), `second_allowed` (segundo pesaje habilitado), `cleared`
    (habilitado para competir), `disqualified` (descalificado por peso), `no_show` (no se presentó al pesaje) y
    `not_required` (Festival y poomsae: no se pesa)."""

    PENDING = "pending"
    FAILED_FIRST = "failed_first"
    SECOND_ALLOWED = "second_allowed"
    CLEARED = "cleared"
    DISQUALIFIED = "disqualified"
    NO_SHOW = "no_show"
    NOT_REQUIRED = "not_required"


def utc_now_naive() -> datetime:
    """Hora del servidor en UTC sin zona, como se guardan todas las columnas `DateTime`."""
    return clock.utc_now().replace(tzinfo=None)


def current_status(
    stored_status: TournamentStatus, registration_deadline: datetime | None, now: datetime
) -> TournamentStatus:
    """El pesaje no se guarda: empieza solo cuando vence la fecha límite (UTC sin zona; `now`, con zona UTC)."""
    deadline_passed = registration_deadline is not None and now.replace(tzinfo=None) >= registration_deadline
    if stored_status == TournamentStatus.REGISTRATION_OPEN and deadline_passed:
        return TournamentStatus.WEIGH_IN
    return stored_status


class Club(Base):
    __tablename__ = "clubs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)

    athletes: Mapped[list["Athlete"]] = relationship(back_populates="club")


class Athlete(Base):
    __tablename__ = "athletes"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    ci: Mapped[str | None] = mapped_column(String(12), unique=True, index=True)
    birth_date: Mapped[date] = mapped_column(Date, nullable=False)
    gender: Mapped[Gender] = mapped_column(Enum(Gender), nullable=False)
    grade: Mapped[Grade] = mapped_column(Enum(Grade), nullable=False)
    weight_kg: Mapped[float] = mapped_column(Float, nullable=False)
    height_cm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    club_id: Mapped[int] = mapped_column(ForeignKey("clubs.id"), nullable=False)
    # La cuenta que maneja al atleta (a lo sumo una); nulo si lo carga solo el organizador.
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True, index=True)

    club: Mapped["Club"] = relationship(back_populates="athletes")
    account: Mapped["Account | None"] = relationship(back_populates="athletes")
    registrations: Mapped[list["Registration"]] = relationship(back_populates="athlete")


class Tournament(Base):
    __tablename__ = "tournaments"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    location: Mapped[str] = mapped_column(String(150), nullable=False)
    # `weigh_in` nunca se guarda: se calcula al leer (ver `current_status`). La fecha límite va en UTC, sin zona.
    stored_status: Mapped[TournamentStatus] = mapped_column(
        "status", Enum(TournamentStatus), nullable=False, default=TournamentStatus.DRAFT
    )
    registration_deadline: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Puntos del ranking de clubes (ver docs/DECISIONS.md, 2026-11-29); se cambian solo en `draft`.
    points_gold: Mapped[int] = mapped_column(Integer, nullable=False, default=7, server_default="7")
    points_silver: Mapped[int] = mapped_column(Integer, nullable=False, default=3, server_default="3")
    points_bronze: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    points_without_fight: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    points_festival: Mapped[int] = mapped_column(Integer, nullable=False, default=7, server_default="7")
    # Hora estimada de los combates (ver docs/DECISIONS.md, 2026-12-01): inicio en UTC sin zona y duración de cada uno.
    matches_start_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    match_duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=10, server_default="10")
    # Minutos para corregir un combate desde su `finished_at` (Abel: el plazo de los reclamos); se cambia solo en `draft`.
    correction_window_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30, server_default="30")
    # Cuándo (UTC sin zona) se armaron los correos de cierre de inscripciones; lleno, no se vuelven a armar.
    closing_emails_queued_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    categories: Mapped[list["Category"]] = relationship(
        back_populates="tournament", cascade="all, delete-orphan"
    )
    grade_groups: Mapped[list["GradeGroup"]] = relationship(
        back_populates="tournament", cascade="all, delete-orphan", order_by="GradeGroup.position"
    )
    age_divisions: Mapped[list["AgeDivision"]] = relationship(
        back_populates="tournament", cascade="all, delete-orphan", order_by="AgeDivision.position"
    )
    # Todas las llaves del torneo, las de categoría y las de exhibición (sin delete-orphan: una llave también cuelga de su categoría).
    brackets: Mapped[list["Bracket"]] = relationship(back_populates="tournament", cascade="all")
    areas: Mapped[list["Area"]] = relationship(back_populates="tournament", cascade="all, delete-orphan", order_by="Area.id")

    @property
    def exhibition_brackets(self) -> list["Bracket"]:
        return [bracket for bracket in self.brackets if bracket.category_id is None]

    @property
    def status(self) -> TournamentStatus:
        return current_status(self.stored_status, self.registration_deadline, clock.utc_now())


# Estructura de categorías de un torneo (ver docs/DECISIONS.md, 2026-11-16). Grupos de grado y divisiones de edad
# se guardan como cortes: cada uno dice desde dónde empieza y termina donde empieza el siguiente, así que no puede
# haber huecos ni solapes. Las categorías se derivan de la estructura: grupo × género × edad × división de peso.
class GradeGroup(Base):
    __tablename__ = "grade_groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    from_grade: Mapped[Grade] = mapped_column(Enum(Grade), nullable=False)
    # Puntaje mínimo de poomsae para cada medalla del competidor único de su categoría; nulo = sin mínimo.
    poomsae_min_gold: Mapped[float | None] = mapped_column(PoomsaeScoreColumn, nullable=True)
    poomsae_min_silver: Mapped[float | None] = mapped_column(PoomsaeScoreColumn, nullable=True)
    poomsae_min_bronze: Mapped[float | None] = mapped_column(PoomsaeScoreColumn, nullable=True)

    tournament: Mapped["Tournament"] = relationship(back_populates="grade_groups")


class AgeDivision(Base):
    __tablename__ = "age_divisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    from_age: Mapped[int] = mapped_column(Integer, nullable=False)

    tournament: Mapped["Tournament"] = relationship(back_populates="age_divisions")
    weight_limits: Mapped[list["WeightLimit"]] = relationship(
        back_populates="age_division", cascade="all, delete-orphan", order_by="WeightLimit.position"
    )

    @property
    def is_festival(self) -> bool:
        return self.position == 0


class WeightLimit(Base):
    """Límite superior de una división de peso: hasta X kg. La última división de cada edad y género es
    «más de» su último límite, así que N límites dan N + 1 divisiones."""

    __tablename__ = "weight_limits"

    id: Mapped[int] = mapped_column(primary_key=True)
    age_division_id: Mapped[int] = mapped_column(ForeignKey("age_divisions.id"), nullable=False)
    gender: Mapped[Gender] = mapped_column(Enum(Gender), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    upper_limit: Mapped[float] = mapped_column(Float, nullable=False)

    age_division: Mapped["AgeDivision"] = relationship(back_populates="weight_limits")


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"), nullable=False)
    discipline: Mapped[Discipline] = mapped_column(
        Enum(Discipline), nullable=False, default=Discipline.SPARRING
    )
    gender: Mapped[Gender] = mapped_column(Enum(Gender), nullable=False)
    age_label: Mapped[str] = mapped_column(String(60), nullable=False)
    min_age: Mapped[int] = mapped_column(Integer, nullable=False)
    max_age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weight_label: Mapped[str] = mapped_column(String(60), nullable=False)
    min_weight: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_weight: Mapped[float | None] = mapped_column(Float, nullable=True)
    rounds_to_win: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    # Festival no tiene grupo de grado ni posición de peso.
    grade_group_id: Mapped[int | None] = mapped_column(ForeignKey("grade_groups.id"), nullable=True)
    age_division_id: Mapped[int] = mapped_column(ForeignKey("age_divisions.id"), nullable=False)
    weight_position: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Área donde pelea la categoría entera; sin área, el reparto de `start` le asigna una.
    area_id: Mapped[int | None] = mapped_column(ForeignKey("areas.id"), nullable=True)

    tournament: Mapped["Tournament"] = relationship(back_populates="categories")
    area: Mapped["Area | None"] = relationship(back_populates="categories")
    grade_group: Mapped["GradeGroup | None"] = relationship()
    age_division: Mapped["AgeDivision"] = relationship()
    registrations: Mapped[list["Registration"]] = relationship(
        back_populates="category", cascade="all, delete-orphan"
    )
    bracket: Mapped["Bracket | None"] = relationship(
        back_populates="category", cascade="all, delete-orphan"
    )

    @property
    def has_bracket(self) -> bool:
        return self.bracket is not None

    @property
    def is_festival(self) -> bool:
        return self.age_division.is_festival

    @property
    def is_poomsae(self) -> bool:
        return self.discipline == Discipline.POOMSAE

    @property
    def grade_group_name(self) -> str | None:
        return self.grade_group.name if self.grade_group else None

    @property
    def name(self) -> str:
        """Nombre completo para mostrar; sin el grupo, dos categorías que solo difieren en él se ven iguales. Poomsae
        lleva la modalidad y no el peso."""
        gender = "Masculino" if self.gender == Gender.MALE else "Femenino"
        if self.is_poomsae:
            parts = ["Poomsae", self.grade_group_name, self.age_label, gender]
        else:
            parts = [self.grade_group_name, self.age_label, gender, self.weight_label]
        return " · ".join(part for part in parts if part)


class Registration(Base):
    __tablename__ = "registrations"
    __table_args__ = (UniqueConstraint("athlete_id", "category_id", name="uq_athlete_category"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("athletes.id"), nullable=False)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), nullable=False)
    weigh_in_status: Mapped[WeighInStatus] = mapped_column(
        Enum(WeighInStatus), nullable=False, default=WeighInStatus.PENDING, server_default=WeighInStatus.PENDING.name
    )
    first_weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    second_weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Premiación: cuándo (UTC sin zona) y quién marcó entregado lo que le tocaba. Qué se entregó no se guarda.
    award_delivered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    award_delivered_by: Mapped[str | None] = mapped_column(String(USERNAME_LENGTH), nullable=True)
    # La cuenta que inscribió; nulo si lo hizo el organizador.
    registered_by_account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True)

    athlete: Mapped["Athlete"] = relationship(back_populates="registrations")
    category: Mapped["Category"] = relationship(back_populates="registrations")
    poomsae_score: Mapped["PoomsaeScore | None"] = relationship(back_populates="registration", cascade="all, delete-orphan")
    poomsae_score_corrections: Mapped[list["PoomsaeScoreCorrection"]] = relationship(
        back_populates="registration", cascade="all, delete-orphan", order_by="PoomsaeScoreCorrection.id"
    )


class PoomsaeScore(Base):
    """Puntaje final de un competidor de poomsae: los pulsadores del club ya promedian jueces, formas y desempate (ver
    docs/DECISIONS.md, 2026-12-03). No reusa `Match`/`RoundScore`, que son de combate. `recorded_by` y `recorded_at`
    son de la carga original: el plazo para corregir corre desde ahí; cada corrección va a `PoomsaeScoreCorrection`."""

    __tablename__ = "poomsae_scores"

    id: Mapped[int] = mapped_column(primary_key=True)
    registration_id: Mapped[int] = mapped_column(ForeignKey("registrations.id"), unique=True, nullable=False)
    score: Mapped[float] = mapped_column(PoomsaeScoreColumn, nullable=False)
    recorded_by: Mapped[str] = mapped_column(String(USERNAME_LENGTH), nullable=False)
    # UTC sin zona.
    recorded_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    registration: Mapped["Registration"] = relationship(back_populates="poomsae_score")


class PoomsaeScoreCorrection(Base):
    """Bitácora de correcciones del puntaje de poomsae de una inscripción: quién, cuándo (UTC sin zona) y el puntaje de
    justo antes. Cuelga de la inscripción y no del puntaje, que una corrección a `null` borra."""

    __tablename__ = "poomsae_score_corrections"

    id: Mapped[int] = mapped_column(primary_key=True)
    registration_id: Mapped[int] = mapped_column(ForeignKey("registrations.id"), nullable=False, index=True)
    corrected_by: Mapped[str] = mapped_column(String(USERNAME_LENGTH), nullable=False)
    corrected_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    previous_score: Mapped[float] = mapped_column(PoomsaeScoreColumn, nullable=False)

    registration: Mapped["Registration"] = relationship(back_populates="poomsae_score_corrections")


# Las llaves de exhibición no tienen categoría ni reglas propias: se gana con 2 rounds.
EXHIBITION_ROUNDS_TO_WIN = 2


class Bracket(Base):
    """Llave de una categoría o, sin categoría, de exhibición (`name` la identifica)."""

    __tablename__ = "brackets"

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), unique=True, nullable=True)
    # Nullable en la base solo porque las migraciones de 0.x únicamente agregan columnas opcionales; el código siempre
    # la llena y la migración completa las llaves existentes.
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"), nullable=True)
    name: Mapped[str | None] = mapped_column(String(60), nullable=True)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    category: Mapped["Category | None"] = relationship(back_populates="bracket")
    tournament: Mapped["Tournament"] = relationship(back_populates="brackets")
    matches: Mapped[list["Match"]] = relationship(
        back_populates="bracket", cascade="all, delete-orphan"
    )

    @property
    def rounds_to_win(self) -> int:
        return self.category.rounds_to_win if self.category else EXHIBITION_ROUNDS_TO_WIN


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (UniqueConstraint("bracket_id", "round_number", "slot", name="uq_match_slot"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    bracket_id: Mapped[int] = mapped_column(ForeignKey("brackets.id"), nullable=False)
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    slot: Mapped[int] = mapped_column(Integer, nullable=False)
    athlete_red_id: Mapped[int | None] = mapped_column(ForeignKey("athletes.id"), nullable=True)
    athlete_blue_id: Mapped[int | None] = mapped_column(ForeignKey("athletes.id"), nullable=True)
    winner_id: Mapped[int | None] = mapped_column(ForeignKey("athletes.id"), nullable=True)
    next_match_id: Mapped[int | None] = mapped_column(ForeignKey("matches.id"), nullable=True)
    forfeited_athlete_id: Mapped[int | None] = mapped_column(ForeignKey("athletes.id"), nullable=True)
    status: Mapped[MatchStatus] = mapped_column(
        Enum(MatchStatus), nullable=False, default=MatchStatus.PENDING
    )
    # Cola del día del evento: área, número en su cola (desde 1, contiguo) y fase. Los pases directos no entran.
    area_id: Mapped[int | None] = mapped_column(ForeignKey("areas.id"), nullable=True)
    queue_position: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Se escribe `stored_phase`; `phase` es nula en un combate terminado (ver la propiedad).
    stored_phase: Mapped[MatchPhase] = mapped_column(
        "phase", Enum(MatchPhase), nullable=False, default=MatchPhase.PENDING, server_default=MatchPhase.PENDING.name
    )
    red_inspected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    blue_inspected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    # Hora real de fin (UTC sin zona), al cargar el round que lo decide o un retiro. No hay hora real de inicio.
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Nulo sin terminar, en un pase directo, un `walkover` automático o un `no_contest`.
    win_method: Mapped[WinMethod | None] = mapped_column(Enum(WinMethod), nullable=True)
    # Quién registró el retiro, abandono o descalificación; cada round guarda el suyo.
    result_recorded_by: Mapped[str | None] = mapped_column(String(USERNAME_LENGTH), nullable=True)

    bracket: Mapped["Bracket"] = relationship(back_populates="matches")
    area: Mapped["Area | None"] = relationship(back_populates="matches")
    round_scores: Mapped[list["RoundScore"]] = relationship(
        back_populates="match", cascade="all, delete-orphan"
    )
    corrections: Mapped[list["MatchCorrection"]] = relationship(
        back_populates="match", cascade="all, delete-orphan", order_by="MatchCorrection.id"
    )

    @property
    def phase(self) -> MatchPhase | None:
        """La fase solo tiene sentido mientras el combate no terminó."""
        return None if self.status in FINAL_MATCH_STATUSES else self.stored_phase

    @property
    def has_both_athletes(self) -> bool:
        return self.athlete_red_id is not None and self.athlete_blue_id is not None

    def side_ahead(self, red: int, blue: int) -> int | None:
        """El atleta del lado con más (puntos de un round o rounds ganados); los empates no llegan acá."""
        return self.athlete_red_id if red > blue else self.athlete_blue_id

    def opponent_of(self, athlete_id: int) -> int | None:
        return self.athlete_blue_id if athlete_id == self.athlete_red_id else self.athlete_red_id


class RoundScore(Base):
    __tablename__ = "round_scores"
    __table_args__ = (UniqueConstraint("match_id", "round_number", name="uq_round_per_match"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), nullable=False)
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    red_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    blue_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    round_winner_id: Mapped[int | None] = mapped_column(ForeignKey("athletes.id"), nullable=True)
    recorded_by: Mapped[str | None] = mapped_column(String(USERNAME_LENGTH), nullable=True)

    match: Mapped["Match"] = relationship(back_populates="round_scores")


class MatchCorrection(Base):
    """Bitácora de correcciones de un combate: quién, cuándo (UTC sin zona) y el resultado de justo antes.

    `previous` = `{"status", "winner_id", "win_method", "forfeited_athlete_id", "round_scores": [{"round_number",
    "red_points", "blue_points"}]}`; el resultado nuevo es el que tiene el combate, o el `previous` de la corrección
    siguiente."""

    __tablename__ = "match_corrections"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), nullable=False, index=True)
    corrected_by: Mapped[str] = mapped_column(String(USERNAME_LENGTH), nullable=False)
    corrected_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    previous: Mapped[dict] = mapped_column(JSON, nullable=False)

    match: Mapped["Match"] = relationship(back_populates="corrections")


class TeamUser(Base):
    """Usuario del equipo del evento, creado por el admin. El admin del `.env` no tiene fila: es el superadmin. No se
    borran, se desactivan: su `username` sigue en las columnas «quién» y en la bitácora."""

    __tablename__ = "team_users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(USERNAME_LENGTH), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())

    role_rows: Mapped[list["TeamUserRole"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", order_by="TeamUserRole.role"
    )

    @property
    def roles(self) -> list[TeamRole]:
        return [row.role for row in self.role_rows]


class TeamUserRole(Base):
    """Un rol de un usuario del equipo; un usuario tiene uno o más."""

    __tablename__ = "team_user_roles"

    user_id: Mapped[int] = mapped_column(ForeignKey("team_users.id"), primary_key=True)
    role: Mapped[TeamRole] = mapped_column(Enum(TeamRole), primary_key=True)

    user: Mapped["TeamUser"] = relationship(back_populates="role_rows")


class Area(Base):
    """Área de competición de un torneo, con el color con que se muestra en la pantalla pública."""

    __tablename__ = "areas"
    __table_args__ = (UniqueConstraint("tournament_id", "name", name="uq_area_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    color: Mapped[str] = mapped_column(String(7), nullable=False)

    tournament: Mapped["Tournament"] = relationship(back_populates="areas")
    categories: Mapped[list["Category"]] = relationship(back_populates="area")
    matches: Mapped[list["Match"]] = relationship(back_populates="area", order_by="Match.queue_position")


class Account(Base):
    """Cuenta de Firebase (instructor, padre o atleta) que maneja sus atletas. Se crea al primer request con su ID token;
    `email` y `name` se copian del token. No se borran, se desactivan."""

    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    firebase_uid: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(EMAIL_LENGTH), nullable=False)
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    athletes: Mapped[list["Athlete"]] = relationship(back_populates="account")


class OutboxEmail(Base):
    """Bandeja de salida: un correo de cierre de inscripciones de un torneo. `account_id` nulo = la copia del
    organizador. Las horas van en UTC sin zona."""

    __tablename__ = "outbox_emails"

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"), nullable=False, index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True)
    to_email: Mapped[str] = mapped_column(String(EMAIL_LENGTH), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[OutboxStatus] = mapped_column(Enum(OutboxStatus), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
