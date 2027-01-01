import enum
from datetime import date, datetime

from sqlalchemy import JSON, Enum, ForeignKey, Numeric, String, Text, UniqueConstraint, false, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app import clock
from app.database import Base


class TournamentStatus(str, enum.Enum):
    __doc__ = (
        "Estado del torneo. El ciclo avanza en un solo sentido, sin volver atrás: `draft` (en preparación: se edita la\n"
        "estructura de categorías y la fecha límite de inscripción), `registration_open` (inscripciones abiertas hasta la\n"
        "fecha límite), `weigh_in` (pesaje: las inscripciones ya cerraron; se llega al vencer la fecha límite o con\n"
        "`close-registration`), `in_progress` (en curso: las llaves ya están sorteadas y se cargan resultados) y `finished`\n"
        "(finalizado)."
    )

    DRAFT = "draft"
    REGISTRATION_OPEN = "registration_open"
    WEIGH_IN = "weigh_in"
    IN_PROGRESS = "in_progress"
    FINISHED = "finished"


class Discipline(str, enum.Enum):
    __doc__ = (
        "Modalidad de la categoría: `sparring` (combate, con llave) o `poomsae` (formas: una lista ordenada por\n"
        "puntaje, sin peso)."
    )

    SPARRING = "sparring"
    POOMSAE = "poomsae"


class Gender(str, enum.Enum):
    __doc__ = "Género: `male` (masculino) o `female` (femenino)."

    MALE = "male"
    FEMALE = "female"


class Grade(str, enum.Enum):
    __doc__ = (
        "Grado del atleta, de menor a mayor: `kup_10` (10mo Kup, cinturón blanco) … `kup_1` (1er Kup, negro-rojo) y\n"
        "`dan` (cinturón negro)."
    )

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
    __doc__ = (
        "Estado del combate: `pending` (pendiente: por jugar o esperando a sus atletas), `bye` (pase directo:\n"
        "el atleta avanza sin pelear), `finished` (terminado: ya tiene ganador; también por abandono con rounds cargados, con `Match.forfeited_athlete_id`\n"
        "del que se fue), `walkover` (ganado sin pelear: un lado\n"
        "quedó descalificado, su rival vino de un combate sin ganador, o el rival no se presentó y el admin registró su\n"
        "retiro, en cuyo caso `Match.forfeited_athlete_id` dice quién; gana el otro y avanza) y `no_contest` (sin\n"
        "combate: los dos lados quedaron descalificados o sin atleta; no hay ganador y nadie avanza)."
    )

    PENDING = "pending"
    BYE = "bye"
    FINISHED = "finished"
    WALKOVER = "walkover"
    NO_CONTEST = "no_contest"


class MatchPhase(str, enum.Enum):
    __doc__ = (
        "Fase del combate en la cola de su área, aparte de `status`: `pending` (en la cola), `called` (llamado a la mesa\n"
        "de inspección) y `ready` (listo: los dos lados inspeccionados; se cumple solo, nadie lo marca). «En combate» (tiene\n"
        "rounds y sigue `pending`) y «terminado» (cualquier otro `status`) no son fases: salen de `status` y los rounds; un\n"
        "combate terminado no tiene fase."
    )

    PENDING = "pending"
    CALLED = "called"
    READY = "ready"


class WinMethod(str, enum.Enum):
    __doc__ = (
        "Motivo de la victoria: `points` (por puntos: el round que decide el combate), `withdrawal` (retiro: el rival no\n"
        "se presentó, se lesionó o abandonó) o `disqualification` (descalificación del rival, la marca la mesa)."
    )

    POINTS = "points"
    WITHDRAWAL = "withdrawal"
    DISQUALIFICATION = "disqualification"


class TeamRole(str, enum.Enum):
    __doc__ = (
        "Rol de un usuario del equipo del evento: `admin` (todo), `control_table` (mesa de control: llama a los atletas y\n"
        "carga rounds y retiros, en cualquier área), `inspector` (mesa de inspección), `weigh_in` (pesaje) y `awards`\n"
        "(premiación). Un usuario puede tener varios."
    )

    ADMIN = "admin"
    CONTROL_TABLE = "control_table"
    INSPECTOR = "inspector"
    WEIGH_IN = "weigh_in"
    AWARDS = "awards"


class OutboxStatus(str, enum.Enum):
    __doc__ = (
        "Estado de un correo de la bandeja: `pending` (por enviar con Brevo), `sent` (enviado), `failed` (Brevo falló en\n"
        "todos los intentos) y `held` (retenido: no había clave de Brevo al armarlo; queda en la bandeja sin enviarse)."
    )

    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
    HELD = "held"


EMAIL_LENGTH = 254

PoomsaeScoreColumn = Numeric(6, 4, asdecimal=False)

USERNAME_LENGTH = 60

FINAL_MATCH_STATUSES = (MatchStatus.BYE, MatchStatus.FINISHED, MatchStatus.WALKOVER, MatchStatus.NO_CONTEST)


class WeighInStatus(str, enum.Enum):
    __doc__ = (
        "Estado del pesaje de una inscripción: `pending` (sin pesar), `failed_first` (no entró en el peso de su categoría\n"
        "en el primer pesaje; espera la decisión del pesaje), `second_allowed` (segundo pesaje habilitado), `cleared`\n"
        "(habilitado para competir), `disqualified` (descalificado por peso), `no_show` (no se presentó al pesaje) y\n"
        "`not_required` (Festival y poomsae: no se pesa)."
    )

    PENDING = "pending"
    FAILED_FIRST = "failed_first"
    SECOND_ALLOWED = "second_allowed"
    CLEARED = "cleared"
    DISQUALIFIED = "disqualified"
    NO_SHOW = "no_show"
    NOT_REQUIRED = "not_required"


class PoomsaeAbsence(str, enum.Enum):
    __doc__ = (
        "Por qué un competidor de poomsae no compitió, marcado por la mesa de control: `no_show` (no se presentó) o\n"
        "`withdrawn` (se retiró)."
    )

    NO_SHOW = "no_show"
    WITHDRAWN = "withdrawn"


def current_status(
    stored_status: TournamentStatus, registration_deadline: datetime | None, now: datetime
) -> TournamentStatus:
    deadline_passed = registration_deadline is not None and now.replace(tzinfo=None) >= registration_deadline
    if stored_status == TournamentStatus.REGISTRATION_OPEN and deadline_passed:
        return TournamentStatus.WEIGH_IN
    return stored_status


class Club(Base):
    __tablename__ = "clubs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)

    athletes: Mapped[list["Athlete"]] = relationship(back_populates="club")


class Athlete(Base):
    __tablename__ = "athletes"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    ci: Mapped[str | None] = mapped_column(String(12), unique=True, index=True)
    birth_date: Mapped[date]
    gender: Mapped[Gender] = mapped_column(Enum(Gender))
    grade: Mapped[Grade] = mapped_column(Enum(Grade))
    weight_kg: Mapped[float]
    height_cm: Mapped[int | None]
    club_id: Mapped[int] = mapped_column(ForeignKey("clubs.id"))
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), index=True)

    club: Mapped["Club"] = relationship(back_populates="athletes")
    account: Mapped["Account | None"] = relationship(back_populates="athletes")
    registrations: Mapped[list["Registration"]] = relationship(back_populates="athlete")


class Tournament(Base):
    __tablename__ = "tournaments"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    date: Mapped[date]
    location: Mapped[str] = mapped_column(String(150))
    stored_status: Mapped[TournamentStatus] = mapped_column(
        "status", Enum(TournamentStatus), default=TournamentStatus.DRAFT
    )
    registration_deadline: Mapped[datetime | None]
    points_gold: Mapped[int] = mapped_column(default=7, server_default="7")
    points_silver: Mapped[int] = mapped_column(default=3, server_default="3")
    points_bronze: Mapped[int] = mapped_column(default=1, server_default="1")
    points_without_fight: Mapped[int] = mapped_column(default=1, server_default="1")
    points_festival: Mapped[int] = mapped_column(default=7, server_default="7")
    matches_start_at: Mapped[datetime | None]
    match_duration_minutes: Mapped[int] = mapped_column(default=10, server_default="10")
    correction_window_minutes: Mapped[int] = mapped_column(default=30, server_default="30")
    closing_emails_queued_at: Mapped[datetime | None]

    categories: Mapped[list["Category"]] = relationship(back_populates="tournament", cascade="all, delete-orphan")
    grade_groups: Mapped[list["GradeGroup"]] = relationship(
        back_populates="tournament", cascade="all, delete-orphan", order_by="GradeGroup.position"
    )
    age_divisions: Mapped[list["AgeDivision"]] = relationship(
        back_populates="tournament", cascade="all, delete-orphan", order_by="AgeDivision.position"
    )
    brackets: Mapped[list["Bracket"]] = relationship(back_populates="tournament", cascade="all")
    areas: Mapped[list["Area"]] = relationship(back_populates="tournament", cascade="all, delete-orphan", order_by="Area.id")

    @property
    def exhibition_brackets(self) -> list["Bracket"]:
        return [bracket for bracket in self.brackets if bracket.category_id is None]

    @property
    def status(self) -> TournamentStatus:
        return current_status(self.stored_status, self.registration_deadline, clock.utc_now())


class GradeGroup(Base):
    __tablename__ = "grade_groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"))
    position: Mapped[int]
    name: Mapped[str] = mapped_column(String(60))
    from_grade: Mapped[Grade] = mapped_column(Enum(Grade))
    poomsae_min_gold: Mapped[float | None] = mapped_column(PoomsaeScoreColumn)
    poomsae_min_silver: Mapped[float | None] = mapped_column(PoomsaeScoreColumn)
    poomsae_min_bronze: Mapped[float | None] = mapped_column(PoomsaeScoreColumn)

    tournament: Mapped["Tournament"] = relationship(back_populates="grade_groups")


class AgeDivision(Base):
    __tablename__ = "age_divisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"))
    position: Mapped[int]
    name: Mapped[str] = mapped_column(String(60))
    from_age: Mapped[int]

    tournament: Mapped["Tournament"] = relationship(back_populates="age_divisions")
    weight_limits: Mapped[list["WeightLimit"]] = relationship(
        back_populates="age_division", cascade="all, delete-orphan", order_by="WeightLimit.position"
    )

    @property
    def is_festival(self) -> bool:
        return self.position == 0


class WeightLimit(Base):
    __tablename__ = "weight_limits"

    id: Mapped[int] = mapped_column(primary_key=True)
    age_division_id: Mapped[int] = mapped_column(ForeignKey("age_divisions.id"))
    gender: Mapped[Gender] = mapped_column(Enum(Gender))
    position: Mapped[int]
    upper_limit: Mapped[float]

    age_division: Mapped["AgeDivision"] = relationship(back_populates="weight_limits")


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"))
    discipline: Mapped[Discipline] = mapped_column(Enum(Discipline), default=Discipline.SPARRING)
    gender: Mapped[Gender] = mapped_column(Enum(Gender))
    age_label: Mapped[str] = mapped_column(String(60))
    min_age: Mapped[int]
    max_age: Mapped[int | None]
    weight_label: Mapped[str] = mapped_column(String(60))
    min_weight: Mapped[float | None]
    max_weight: Mapped[float | None]
    rounds_to_win: Mapped[int] = mapped_column(default=2)
    grade_group_id: Mapped[int | None] = mapped_column(ForeignKey("grade_groups.id"))
    age_division_id: Mapped[int] = mapped_column(ForeignKey("age_divisions.id"))
    weight_position: Mapped[int | None]
    area_id: Mapped[int | None] = mapped_column(ForeignKey("areas.id"))

    tournament: Mapped["Tournament"] = relationship(back_populates="categories")
    area: Mapped["Area | None"] = relationship(back_populates="categories")
    grade_group: Mapped["GradeGroup | None"] = relationship()
    age_division: Mapped["AgeDivision"] = relationship()
    registrations: Mapped[list["Registration"]] = relationship(back_populates="category", cascade="all, delete-orphan")
    bracket: Mapped["Bracket | None"] = relationship(back_populates="category", cascade="all, delete-orphan")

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
    athlete_id: Mapped[int] = mapped_column(ForeignKey("athletes.id"))
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    weigh_in_status: Mapped[WeighInStatus] = mapped_column(
        Enum(WeighInStatus), default=WeighInStatus.PENDING, server_default=WeighInStatus.PENDING.name
    )
    first_weight_kg: Mapped[float | None]
    second_weight_kg: Mapped[float | None]
    poomsae_absence: Mapped[PoomsaeAbsence | None] = mapped_column(Enum(PoomsaeAbsence, native_enum=False, length=20))
    award_delivered_at: Mapped[datetime | None]
    award_delivered_by: Mapped[str | None] = mapped_column(String(USERNAME_LENGTH))
    registered_by_account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    club_id: Mapped[int | None] = mapped_column(ForeignKey("clubs.id", name="fk_registrations_club_id_clubs"))

    athlete: Mapped["Athlete"] = relationship(back_populates="registrations")
    category: Mapped["Category"] = relationship(back_populates="registrations")
    club: Mapped["Club | None"] = relationship()
    poomsae_score: Mapped["PoomsaeScore | None"] = relationship(back_populates="registration", cascade="all, delete-orphan")
    poomsae_score_corrections: Mapped[list["PoomsaeScoreCorrection"]] = relationship(
        back_populates="registration", cascade="all, delete-orphan", order_by="PoomsaeScoreCorrection.id"
    )

    @property
    def tournament_id(self) -> int:
        return self.category.tournament_id


class PoomsaeScore(Base):
    __tablename__ = "poomsae_scores"

    id: Mapped[int] = mapped_column(primary_key=True)
    registration_id: Mapped[int] = mapped_column(ForeignKey("registrations.id"), unique=True)
    score: Mapped[float] = mapped_column(PoomsaeScoreColumn)
    recorded_by: Mapped[str] = mapped_column(String(USERNAME_LENGTH))
    recorded_at: Mapped[datetime]

    registration: Mapped["Registration"] = relationship(back_populates="poomsae_score")


class PoomsaeScoreCorrection(Base):
    __tablename__ = "poomsae_score_corrections"

    id: Mapped[int] = mapped_column(primary_key=True)
    registration_id: Mapped[int] = mapped_column(ForeignKey("registrations.id"), index=True)
    corrected_by: Mapped[str] = mapped_column(String(USERNAME_LENGTH))
    corrected_at: Mapped[datetime]
    previous_score: Mapped[float] = mapped_column(PoomsaeScoreColumn)

    registration: Mapped["Registration"] = relationship(back_populates="poomsae_score_corrections")


EXHIBITION_ROUNDS_TO_WIN = 2


class Bracket(Base):
    __tablename__ = "brackets"

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), unique=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"), nullable=True)
    name: Mapped[str | None] = mapped_column(String(60))
    size: Mapped[int]
    generated_at: Mapped[datetime] = mapped_column(default=clock.utc_now_naive)

    category: Mapped["Category | None"] = relationship(back_populates="bracket")
    tournament: Mapped["Tournament"] = relationship(back_populates="brackets")
    matches: Mapped[list["Match"]] = relationship(back_populates="bracket", cascade="all, delete-orphan")

    @property
    def rounds_to_win(self) -> int:
        return self.category.rounds_to_win if self.category else EXHIBITION_ROUNDS_TO_WIN


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (UniqueConstraint("bracket_id", "round_number", "slot", name="uq_match_slot"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    bracket_id: Mapped[int] = mapped_column(ForeignKey("brackets.id"))
    round_number: Mapped[int]
    slot: Mapped[int]
    athlete_red_id: Mapped[int | None] = mapped_column(ForeignKey("athletes.id"))
    athlete_blue_id: Mapped[int | None] = mapped_column(ForeignKey("athletes.id"))
    winner_id: Mapped[int | None] = mapped_column(ForeignKey("athletes.id"))
    next_match_id: Mapped[int | None] = mapped_column(ForeignKey("matches.id"))
    forfeited_athlete_id: Mapped[int | None] = mapped_column(ForeignKey("athletes.id"))
    status: Mapped[MatchStatus] = mapped_column(Enum(MatchStatus), default=MatchStatus.PENDING)
    area_id: Mapped[int | None] = mapped_column(ForeignKey("areas.id"))
    queue_position: Mapped[int | None]
    stored_phase: Mapped[MatchPhase] = mapped_column(
        "phase", Enum(MatchPhase), default=MatchPhase.PENDING, server_default=MatchPhase.PENDING.name
    )
    red_inspected: Mapped[bool] = mapped_column(default=False, server_default=false())
    blue_inspected: Mapped[bool] = mapped_column(default=False, server_default=false())
    finished_at: Mapped[datetime | None]
    win_method: Mapped[WinMethod | None] = mapped_column(Enum(WinMethod))
    result_recorded_by: Mapped[str | None] = mapped_column(String(USERNAME_LENGTH))

    bracket: Mapped["Bracket"] = relationship(back_populates="matches")
    area: Mapped["Area | None"] = relationship(back_populates="matches")
    round_scores: Mapped[list["RoundScore"]] = relationship(back_populates="match", cascade="all, delete-orphan")
    corrections: Mapped[list["MatchCorrection"]] = relationship(
        back_populates="match", cascade="all, delete-orphan", order_by="MatchCorrection.id"
    )

    @property
    def phase(self) -> MatchPhase | None:
        return None if self.status in FINAL_MATCH_STATUSES else self.stored_phase

    @property
    def not_started(self) -> bool:
        return self.status == MatchStatus.PENDING and not self.round_scores

    @property
    def in_combat(self) -> bool:
        return self.status == MatchStatus.PENDING and bool(self.round_scores)

    @property
    def tournament_id(self) -> int:
        return self.bracket.tournament_id

    @property
    def has_both_athletes(self) -> bool:
        return self.athlete_red_id is not None and self.athlete_blue_id is not None

    def side_ahead(self, red: int, blue: int) -> int | None:
        return self.athlete_red_id if red > blue else self.athlete_blue_id

    def opponent_of(self, athlete_id: int) -> int | None:
        return self.athlete_blue_id if athlete_id == self.athlete_red_id else self.athlete_red_id


class RoundScore(Base):
    __tablename__ = "round_scores"
    __table_args__ = (UniqueConstraint("match_id", "round_number", name="uq_round_per_match"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"))
    round_number: Mapped[int]
    red_points: Mapped[int] = mapped_column(default=0)
    blue_points: Mapped[int] = mapped_column(default=0)
    round_winner_id: Mapped[int | None] = mapped_column(ForeignKey("athletes.id"))
    recorded_by: Mapped[str | None] = mapped_column(String(USERNAME_LENGTH))

    match: Mapped["Match"] = relationship(back_populates="round_scores")


class MatchCorrection(Base):
    __tablename__ = "match_corrections"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), index=True)
    corrected_by: Mapped[str] = mapped_column(String(USERNAME_LENGTH))
    corrected_at: Mapped[datetime]
    previous: Mapped[dict] = mapped_column(JSON)

    match: Mapped["Match"] = relationship(back_populates="corrections")


class TeamUser(Base):
    __tablename__ = "team_users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(USERNAME_LENGTH), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())

    role_rows: Mapped[list["TeamUserRole"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", order_by="TeamUserRole.role"
    )

    @property
    def roles(self) -> list[TeamRole]:
        return [row.role for row in self.role_rows]


class TeamUserRole(Base):
    __tablename__ = "team_user_roles"

    user_id: Mapped[int] = mapped_column(ForeignKey("team_users.id"), primary_key=True)
    role: Mapped[TeamRole] = mapped_column(Enum(TeamRole), primary_key=True)

    user: Mapped["TeamUser"] = relationship(back_populates="role_rows")


class Area(Base):
    __tablename__ = "areas"
    __table_args__ = (UniqueConstraint("tournament_id", "name", name="uq_area_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"))
    name: Mapped[str] = mapped_column(String(60))
    color: Mapped[str] = mapped_column(String(7))

    tournament: Mapped["Tournament"] = relationship(back_populates="areas")
    categories: Mapped[list["Category"]] = relationship(back_populates="area")
    matches: Mapped[list["Match"]] = relationship(back_populates="area", order_by="Match.queue_position")


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    firebase_uid: Mapped[str] = mapped_column(String(128), unique=True)
    email: Mapped[str] = mapped_column(String(EMAIL_LENGTH))
    name: Mapped[str | None] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_at: Mapped[datetime]

    athletes: Mapped[list["Athlete"]] = relationship(back_populates="account")


class OutboxEmail(Base):
    __tablename__ = "outbox_emails"

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"), index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    to_email: Mapped[str] = mapped_column(String(EMAIL_LENGTH))
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[OutboxStatus] = mapped_column(Enum(OutboxStatus))
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    last_error: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime]
    sent_at: Mapped[datetime | None]
