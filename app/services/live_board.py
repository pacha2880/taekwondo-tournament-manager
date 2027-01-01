import hashlib
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property
from typing import Literal

from sqlalchemy import event, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import Bracket, Category, Match, MatchStatus, Tournament
from app.schemas.areas import LiveAreaRead, LiveBoardRead
from app.schemas.base import as_utc
from app.schemas.matches import MatchRead, ScheduledMatchRead
from app.services.brackets import fill_athlete_details
from app.services.competing_club import competing_clubs, select_athletes_competing_for
from app.services.schedule import estimated_start_times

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


def _flush_queue_changes_of_this_session_before_reading_it(db: Session) -> None:
    db.flush()


def scheduled_match_reads(db: Session, tournament: Tournament, matches: list[Match]) -> list[ScheduledMatchRead]:
    areas = {area.id: area for area in tournament.areas}
    estimates: dict[int, object] = {}
    _flush_queue_changes_of_this_session_before_reading_it(db)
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
    _fill_athlete_details(db, tournament, matches, reads)
    return reads


def load_matches(db: Session, statement) -> list[Match]:
    return list(
        db.scalars(
            statement.options(
                selectinload(Match.round_scores),
                selectinload(Match.bracket).selectinload(Bracket.category).selectinload(Category.grade_group),
            )
        )
    )


def matches_of_athletes(db: Session, tournament: Tournament, athlete_ids) -> list[ScheduledMatchRead]:
    matches = load_matches(
        db,
        select(Match)
        .join(Bracket)
        .where(
            Bracket.tournament_id == tournament.id,
            Match.status != MatchStatus.BYE,
            or_(Match.athlete_red_id.in_(athlete_ids), Match.athlete_blue_id.in_(athlete_ids)),
        )
        .order_by(Match.area_id.is_(None), Match.area_id, Match.queue_position, Match.round_number, Match.id),
    )
    return scheduled_match_reads(db, tournament, matches)


def matches_of_club(db: Session, tournament: Tournament, club_id: int) -> list[ScheduledMatchRead]:
    return matches_of_athletes(db, tournament, select_athletes_competing_for(club_id, tournament.id))


def _fill_athlete_details(
    db: Session, tournament: Tournament, matches: list[Match], reads: list[ScheduledMatchRead]
) -> None:
    by_category: dict[int | None, list[ScheduledMatchRead]] = {}
    for match, read in zip(matches, reads):
        by_category.setdefault(match.bracket.category_id, []).append(read)
    for category_id, category_reads in by_category.items():
        fill_athlete_details(db, category_id, category_reads)
    athlete_ids = {i for read in reads for i in (read.athlete_red_id, read.athlete_blue_id) if i is not None}
    if not athlete_ids:
        return
    club_names = {athlete_id: club.name for athlete_id, club in competing_clubs(db, tournament.id, athlete_ids).items()}
    for read in reads:
        read.athlete_red_club_name = club_names.get(read.athlete_red_id)
        read.athlete_blue_club_name = club_names.get(read.athlete_blue_id)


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
        current = next((read for read in pending if read.in_combat), None)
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
    board: LiveBoardRead | None
    body: bytes
    etag: str

    @property
    def text(self) -> str:
        return self.body.decode()


@dataclass(frozen=True)
class BoardEvent:
    name: Literal["snapshot", "area"]
    data: str

    @cached_property
    def frame(self) -> bytes:
        return f"event: {self.name}\ndata: {self.data}\n\n".encode()


_history: dict[int, OrderedDict[int, Snapshot]] = {}
_events: dict[tuple[int, int, int], tuple[BoardEvent, ...]] = {}
_history_and_events_lock = threading.Lock()
_build_lock = threading.Lock()
MISSING_SIZE = 256
_missing_tournament_seen_at_version: dict[int, int] = {}


def get_snapshot(tournament_id: int, session_factory: Callable[[], Session]) -> Snapshot:
    version = current_version()
    if cached := _cached(tournament_id, version):
        return cached
    if _missing_tournament_seen_at_version.get(tournament_id) == version:
        return Snapshot(version, None, b"", "")
    with _build_lock:
        if cached := _cached(tournament_id, version):
            return cached
        with session_factory() as db:
            board = build_board(db, tournament_id)
        if board is None:
            if len(_missing_tournament_seen_at_version) >= MISSING_SIZE:
                _missing_tournament_seen_at_version.clear()
            _missing_tournament_seen_at_version[tournament_id] = version
            return Snapshot(version, None, b"", "")
        body = board.model_dump_json().encode()
        snapshot = Snapshot(version, board, body, f'"{hashlib.sha1(body).hexdigest()}"')
        _remember(tournament_id, snapshot)
        return snapshot


def is_fresh(tournament_id: int) -> bool:
    return _cached(tournament_id, current_version()) is not None


def _cached(tournament_id: int, version: int) -> Snapshot | None:
    with _history_and_events_lock:
        history = _history.get(tournament_id)
        latest = next(reversed(history.values())) if history else None
    return latest if latest and latest.version == version else None


def _remember(tournament_id: int, snapshot: Snapshot) -> None:
    with _history_and_events_lock:
        history = _history.setdefault(tournament_id, OrderedDict())
        history[snapshot.version] = snapshot
        while len(history) > HISTORY_SIZE:
            forgotten, _ = history.popitem(last=False)
            for key in [k for k in _events if k[0] == tournament_id and forgotten in k[1:]]:
                del _events[key]


def events_between(tournament_id: int, previous: Snapshot | None, current: Snapshot) -> tuple[BoardEvent, ...]:
    if previous is not None and previous.version == current.version:
        return ()
    with _history_and_events_lock:
        known = previous is not None and previous.version in _history.get(tournament_id, {})
        cached = _events.get((tournament_id, previous.version, current.version)) if known else None
    if not known:
        return (BoardEvent("snapshot", current.text),)
    if cached is None:
        cached = tuple(board_events(previous.board, current.board))
        with _history_and_events_lock:
            _events[(tournament_id, previous.version, current.version)] = cached
    return cached


def board_events(previous: LiveBoardRead, current: LiveBoardRead) -> list[BoardEvent]:
    if _board_shape(previous) != _board_shape(current):
        return [BoardEvent("snapshot", current.model_dump_json())]
    return [
        BoardEvent("area", after.model_dump_json()) for before, after in zip(previous.areas, current.areas) if before != after
    ]


def _board_shape(board: LiveBoardRead) -> tuple:
    return board.tournament_name, board.status, [(area.id, area.name, area.color) for area in board.areas]
