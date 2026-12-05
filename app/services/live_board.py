"""Foto de las áreas de un torneo y sus eventos, compartidas entre todos los que miran la pantalla en vivo."""

from dataclasses import dataclass

from app.schemas import LiveBoardRead

HISTORY_SIZE = 8


@dataclass(frozen=True)
class Snapshot:
    version: int
    board: LiveBoardRead | None
    body: bytes
    etag: str


@dataclass(frozen=True)
class BoardEvent:
    name: str
    data: str


def get_snapshot(tournament_id, session_factory) -> Snapshot:
    raise NotImplementedError


def board_events(previous, current) -> list[BoardEvent]:
    raise NotImplementedError


def events_between(tournament_id, previous, current) -> list[BoardEvent]:
    raise NotImplementedError
