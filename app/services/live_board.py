"""Pantalla pública en vivo: la foto de las áreas de un torneo, compartida entre todos los que la miran.

Por qué así (ver docs/DECISIONS.md, 2026-11-30): en Render gratis (0,1 CPU, 5 GB/mes) y con Neon contando horas de
cómputo, ningún cliente puede consultar la base. Cada commit, de cualquier sesión, sube un contador en memoria; la foto
de un torneo se arma una vez por versión y la sirven todos (el `GET` con ETag y el stream SSE). Vale porque la API corre
en un solo proceso: con varios procesos el contador tendría que salir de la base (por ejemplo `LISTEN/NOTIFY`).
"""

import hashlib
import threading
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import event, select
from sqlalchemy.orm import Session, selectinload

from app.models import Athlete, Bracket, Club, Match, MatchStatus, Tournament
from app.schemas import LiveAreaRead, LiveBoardRead, LiveMatchRead, LiveScoreRead
from app.services.brackets import match_reads

_version = 0
_version_lock = threading.Lock()


@event.listens_for(Session, "after_commit")
def _bump_version(_session: Session) -> None:
    global _version
    with _version_lock:
        _version += 1


def current_version() -> int:
    return _version


@dataclass(frozen=True)
class Snapshot:
    version: int
    board: LiveBoardRead | None  # None: el torneo no existe
    body: bytes
    etag: str


_cache: dict[int, Snapshot] = {}
_build_lock = threading.Lock()


def reset() -> None:
    """Vacía la caché (los tests usan una base nueva en cada uno)."""
    _cache.clear()


def get_snapshot(tournament_id: int, session_factory: Callable[[], Session]) -> Snapshot:
    """La foto vigente del torneo: de la caché si nada cambió desde que se armó; si no, se arma una sola vez aunque la
    pidan muchos a la vez. Es bloqueante (consulta la base): desde código async, correrla en un hilo."""
    version = current_version()
    cached = _cache.get(tournament_id)
    if cached and cached.version == version:
        return cached
    with _build_lock:
        cached = _cache.get(tournament_id)
        if cached and cached.version == version:
            return cached
        with session_factory() as db:
            board = build_board(db, tournament_id)
        body = board.model_dump_json().encode() if board else b""
        snapshot = Snapshot(version, board, body, f'"{hashlib.sha1(body).hexdigest()}"')
        _cache[tournament_id] = snapshot
        return snapshot


def is_fresh(tournament_id: int) -> bool:
    cached = _cache.get(tournament_id)
    return cached is not None and cached.version == current_version()


def build_board(db: Session, tournament_id: int) -> LiveBoardRead | None:
    tournament = db.get(Tournament, tournament_id)
    if tournament is None:
        return None
    area_ids = [area.id for area in tournament.areas]
    matches = db.scalars(
        select(Match)
        .where(Match.area_id.in_(area_ids), Match.status == MatchStatus.PENDING)
        .order_by(Match.area_order, Match.id)
        .options(
            selectinload(Match.round_scores),
            selectinload(Match.bracket).selectinload(Bracket.category),
        )
    ).all()
    reads = match_reads(db, list(matches), LiveMatchRead)
    _fill_club_names(db, reads)
    by_area: dict[int, list[LiveMatchRead]] = {area_id: [] for area_id in area_ids}
    for match, read in zip(matches, reads):
        by_area[match.area_id].append(read)
    areas = []
    for area in tournament.areas:
        pending = by_area[area.id]
        current = next((read for read in pending if read.live is not None), None)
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


def _fill_club_names(db: Session, reads: list[LiveMatchRead]) -> None:
    athlete_ids = {i for read in reads for i in (read.athlete_red_id, read.athlete_blue_id) if i is not None}
    if not athlete_ids:
        return
    clubs = dict(db.execute(select(Athlete.id, Club.name).join(Club).where(Athlete.id.in_(athlete_ids))).all())
    for read in reads:
        read.athlete_red_club_name = clubs.get(read.athlete_red_id)
        read.athlete_blue_club_name = clubs.get(read.athlete_blue_id)


@dataclass(frozen=True)
class BoardEvent:
    name: str  # snapshot | area | score
    data: dict


def board_events(previous: LiveBoardRead | None, current: LiveBoardRead) -> list[BoardEvent]:
    """Lo mínimo que hay que mandarle a quien ya tiene `previous` para que quede con `current`: el marcador solo
    (`score`, unos 100 bytes, lo más frecuente) si en un área cambiaron únicamente los puntos en vivo; el área entera
    (`area`) si cambió otra cosa; todo (`snapshot`) al conectar o si cambiaron las áreas o el torneo."""
    if previous is None or _board_shape(previous) != _board_shape(current):
        return [BoardEvent("snapshot", current.model_dump(mode="json"))]
    events = []
    for before, after in zip(previous.areas, current.areas):
        if before == after:
            continue
        score = _score_change(before, after)
        events.append(score or BoardEvent("area", after.model_dump(mode="json")))
    return events


def _board_shape(board: LiveBoardRead) -> tuple:
    return board.tournament_name, board.status, [(area.id, area.name, area.color) for area in board.areas]


def _score_change(before: LiveAreaRead, after: LiveAreaRead) -> BoardEvent | None:
    if before.current_match is None or after.current_match is None:
        return None
    same_otherwise = before.model_copy(update={"current_match": before.current_match.model_copy(update={"live": None})}) == (
        after.model_copy(update={"current_match": after.current_match.model_copy(update={"live": None})})
    )
    if not same_otherwise:
        return None
    live: LiveScoreRead = after.current_match.live
    return BoardEvent(
        "score",
        {"area_id": after.id, "match_id": after.current_match.id, **live.model_dump(mode="json")},
    )
