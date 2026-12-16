"""Lo público del día del evento: combates de la cola con su hora estimada, y la foto de las áreas de un torneo que
comparten todos los que miran la pantalla en vivo.

Por qué así (ver docs/DECISIONS.md, 2026-12-04): en Render gratis (0,1 CPU, 5 GB/mes) y con Neon contando horas de
cómputo, ningún cliente puede consultar la base. Cada commit, de cualquier sesión, sube un contador en memoria; la foto
de un torneo se arma una vez por versión y los eventos del stream, una vez por par de versiones (previa, nueva), y los
sirven todos los clientes. Vale porque la API corre en un solo proceso (un solo worker de uvicorn): con varios, cada uno
tendría su contador y su caché, y el contador tendría que salir de la base (por ejemplo `LISTEN/NOTIFY`).
"""

import hashlib
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property

from sqlalchemy import event, select
from sqlalchemy.orm import Session, selectinload

from app.models import Athlete, Bracket, Category, Club, Match, MatchStatus, Tournament
from app.schemas import LiveAreaRead, LiveBoardRead, MatchRead, ScheduledMatchRead, as_utc
from app.services.brackets import fill_athlete_details
from app.services.schedule import estimated_start_times

# Cuántas fotos (versiones) recuerda cada torneo: un cliente cuya foto previa ya no está recibe el snapshot completo.
HISTORY_SIZE = 8

_version = 0
_version_lock = threading.Lock()


@event.listens_for(Session, "after_commit")
def _bump_version(_session: Session) -> None:
    global _version
    with _version_lock:
        _version += 1


def current_version() -> int:
    return _version


# --- Combates de la cola con todo lo que hace falta para mostrarlos --------------------------------------------------


def scheduled_match_reads(db: Session, tournament: Tournament, matches: list[Match]) -> list[ScheduledMatchRead]:
    """`ScheduledMatchRead` de combates del torneo, en el mismo orden: nombres, clubes, área y hora estimada. Nunca CI,
    fecha de nacimiento ni peso: es público."""
    areas = {area.id: area for area in tournament.areas}
    estimates: dict[int, object] = {}
    db.flush()  # la cola pudo cambiar en esta misma sesión: se lee de la base, no de lo que quedó cargado
    for area_id in {m.area_id for m in matches if m.area_id in areas}:
        db.expire(areas[area_id], ["matches"])
        estimates.update(estimated_start_times(tournament, areas[area_id]))
    reads = []
    for match in matches:
        bracket = match.bracket
        area = areas.get(match.area_id)
        data = MatchRead.model_validate(match).model_dump()
        data.update(
            bracket_id=bracket.id,
            category_id=bracket.category_id,
            bracket_name=bracket.category.name if bracket.category else bracket.name,
            bracket_rounds=bracket.size.bit_length() - 1,
            rounds_to_win=bracket.rounds_to_win,
            area_name=area.name if area else None,
            area_color=area.color if area else None,
            estimated_start_at=as_utc(estimates.get(match.id)),
        )
        reads.append(ScheduledMatchRead(**data))
    _fill_athlete_details(db, matches, reads)
    return reads


def load_matches(db: Session, statement) -> list[Match]:
    """Ejecuta una consulta de combates con lo que `scheduled_match_reads` necesita ya cargado."""
    return list(
        db.scalars(
            statement.options(
                selectinload(Match.round_scores),
                selectinload(Match.bracket).selectinload(Bracket.category).selectinload(Category.grade_group),
            )
        )
    )


def _fill_athlete_details(db: Session, matches: list[Match], reads: list[ScheduledMatchRead]) -> None:
    by_category: dict[int | None, list[ScheduledMatchRead]] = {}
    for match, read in zip(matches, reads):
        by_category.setdefault(match.bracket.category_id, []).append(read)
    for category_id, category_reads in by_category.items():
        fill_athlete_details(db, category_id, category_reads)
    athlete_ids = {i for read in reads for i in (read.athlete_red_id, read.athlete_blue_id) if i is not None}
    if not athlete_ids:
        return
    clubs = dict(db.execute(select(Athlete.id, Club.name).join(Club).where(Athlete.id.in_(athlete_ids))).all())
    for read in reads:
        read.athlete_red_club_name = clubs.get(read.athlete_red_id)
        read.athlete_blue_club_name = clubs.get(read.athlete_blue_id)


# --- La foto de las áreas ---------------------------------------------------------------------------------------------


def build_board(db: Session, tournament_id: int) -> LiveBoardRead | None:
    tournament = db.get(Tournament, tournament_id)
    if tournament is None:
        return None
    area_ids = [area.id for area in tournament.areas]
    matches = load_matches(
        db,
        select(Match)
        .where(Match.area_id.in_(area_ids), Match.status == MatchStatus.PENDING)
        .order_by(Match.queue_position, Match.id),
    )
    by_area: dict[int, list[ScheduledMatchRead]] = {area_id: [] for area_id in area_ids}
    for match, read in zip(matches, scheduled_match_reads(db, tournament, matches)):
        by_area[match.area_id].append(read)
    areas = []
    for area in tournament.areas:
        pending = by_area[area.id]
        current = next((read for read in pending if read.round_scores), None)
        areas.append(
            LiveAreaRead(
                id=area.id,
                name=area.name,
                color=area.color,
                current_match=current,
                next_matches=[read for read in pending if read is not current],
            )
        )
    return LiveBoardRead(
        tournament_id=tournament.id, tournament_name=tournament.name, status=tournament.status, areas=areas
    )


@dataclass(frozen=True)
class Snapshot:
    version: int
    board: LiveBoardRead | None  # None: el torneo no existe
    body: bytes
    etag: str

    @property
    def text(self) -> str:
        return self.body.decode()


@dataclass(frozen=True)
class BoardEvent:
    name: str  # snapshot | area
    data: str  # JSON ya serializado (compacto: sin saltos de línea)

    @cached_property
    def frame(self) -> bytes:
        """El evento como lo manda el stream (formato SSE). Se arma una vez y se escribe igual a cada cliente."""
        return f"event: {self.name}\ndata: {self.data}\n\n".encode()


# Por torneo, las últimas fotos por versión y los eventos ya calculados por par de versiones (previa, nueva).
_history: dict[int, OrderedDict[int, Snapshot]] = {}
_events: dict[tuple[int, int, int], tuple[BoardEvent, ...]] = {}
_lock = threading.Lock()  # protege `_history` y `_events`; los hilos del pool arman fotos a la vez que el loop lee
_build_lock = threading.Lock()
# Ids sin torneo, con la versión en que se vio: un anónimo que prueba ids no consulta la base en cada request. Con tope.
MISSING_SIZE = 256
_missing: dict[int, int] = {}


def get_snapshot(tournament_id: int, session_factory: Callable[[], Session]) -> Snapshot:
    """La foto vigente del torneo: la guardada si nada cambió desde que se armó; si no, se arma una sola vez aunque la
    pidan muchos a la vez. Es bloqueante (consulta la base): desde código async, correrla en un hilo."""
    version = current_version()
    if cached := _cached(tournament_id, version):
        return cached
    if _missing.get(tournament_id) == version:
        return Snapshot(version, None, b"", "")
    with _build_lock:
        if cached := _cached(tournament_id, version):
            return cached
        with session_factory() as db:
            board = build_board(db, tournament_id)
        if board is None:
            if len(_missing) >= MISSING_SIZE:
                _missing.clear()
            _missing[tournament_id] = version
            return Snapshot(version, None, b"", "")
        body = board.model_dump_json().encode()
        snapshot = Snapshot(version, board, body, f'"{hashlib.sha1(body).hexdigest()}"')
        _remember(tournament_id, snapshot)
        return snapshot


def is_fresh(tournament_id: int) -> bool:
    return _cached(tournament_id, current_version()) is not None


def _cached(tournament_id: int, version: int) -> Snapshot | None:
    """La última foto guardada del torneo, si es de `version`."""
    with _lock:
        history = _history.get(tournament_id)
        latest = next(reversed(history.values())) if history else None
    return latest if latest and latest.version == version else None


def _remember(tournament_id: int, snapshot: Snapshot) -> None:
    with _lock:
        history = _history.setdefault(tournament_id, OrderedDict())
        history[snapshot.version] = snapshot
        while len(history) > HISTORY_SIZE:
            forgotten, _ = history.popitem(last=False)
            for key in [k for k in _events if k[0] == tournament_id and forgotten in k[1:]]:
                del _events[key]


# --- Eventos del stream ------------------------------------------------------------------------------------------------


def events_between(tournament_id: int, previous: Snapshot | None, current: Snapshot) -> tuple[BoardEvent, ...]:
    """Lo que hay que mandarle a quien tiene la foto `previous` para que quede con `current`. Se calcula una vez por par
    de versiones y lo comparten todos los clientes; si `previous` ya no está en la memoria del torneo (el cliente quedó
    muy atrás) o no hay (recién conecta), va el snapshot completo."""
    if previous is not None and previous.version == current.version:
        return ()
    with _lock:
        known = previous is not None and previous.version in _history.get(tournament_id, {})
        cached = _events.get((tournament_id, previous.version, current.version)) if known else None
    if not known:
        return (BoardEvent("snapshot", current.text),)
    if cached is None:
        cached = tuple(board_events(previous.board, current.board))
        with _lock:
            _events[(tournament_id, previous.version, current.version)] = cached
    return cached


def board_events(previous: LiveBoardRead, current: LiveBoardRead) -> list[BoardEvent]:
    """El área entera (`area`) de cada área que cambió, o todo (`snapshot`) si cambiaron las áreas o el torneo."""
    if _board_shape(previous) != _board_shape(current):
        return [BoardEvent("snapshot", current.model_dump_json())]
    return [
        BoardEvent("area", after.model_dump_json()) for before, after in zip(previous.areas, current.areas) if before != after
    ]


def _board_shape(board: LiveBoardRead) -> tuple:
    return board.tournament_name, board.status, [(area.id, area.name, area.color) for area in board.areas]
