"""Piezas compartidas de los tests de la hora estimada, «Mis combates» y `/live` (0.11.0).

La cola y las fases las arman otros bloques: acá se arman directo en la base con `db_session`. Los tests las importan
(`from tests.schedule_fixtures import *`) para que pytest las encuentre.
"""

from datetime import datetime

import pytest
from sqlalchemy import select

from app.models import Area, Match, MatchStatus, Tournament

START = datetime(2027, 5, 10, 13, 0)  # `matches_start_at`: UTC sin zona, como se guarda
SENSITIVE_FIELDS = {"birth_date", "weight_kg", "first_weight_kg", "second_weight_kg", "ci", "height_cm"}


def at(hour: int, minute: int) -> datetime:
    return datetime(2027, 5, 10, hour, minute)


def iso(hour: int, minute: int) -> str:
    return f"2027-05-10T{hour:02d}:{minute:02d}:00Z"


def keys_of(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from keys_of(item)
    elif isinstance(value, list):
        for item in value:
            yield from keys_of(item)


def place_in_queue(db_session, area_id: int, *match_ids: int) -> None:
    """Deja esos combates como toda la cola del área, numerados desde 1 en ese orden (`start` ya había repartido los
    combates: los demás del área quedan fuera de la cola)."""
    for match in db_session.scalars(select(Match).where(Match.area_id == area_id)):
        match.area_id, match.queue_position = None, None
    for position, match_id in enumerate(match_ids, start=1):
        match = db_session.get(Match, match_id)
        match.area_id, match.queue_position = area_id, position
    db_session.commit()


def set_start(db_session, tournament_id: int, start: datetime | None = START, duration: int | None = None) -> None:
    tournament = db_session.get(Tournament, tournament_id)
    tournament.matches_start_at = start
    if duration is not None:
        tournament.match_duration_minutes = duration
    db_session.commit()


def finish_match(db_session, match_id: int, finished_at: datetime | None, status=MatchStatus.FINISHED) -> None:
    match = db_session.get(Match, match_id)
    match.status, match.finished_at = status, finished_at
    match.winner_id = match.athlete_red_id
    db_session.commit()


@pytest.fixture()
def semifinals(client, club, category, register_n_athletes, generate_bracket):
    """Torneo en curso con 4 inscritos: (semifinal 1, semifinal 2, final) como los devuelve la API."""
    register_n_athletes(client, club, category, 4)
    matches = generate_bracket(client, category).json()["matches"]
    first, second = sorted((m for m in matches if m["round_number"] == 1), key=lambda m: m["slot"])
    [final] = [m for m in matches if m["round_number"] == 2]
    return first, second, final


@pytest.fixture()
def areas(db_session, category):
    """Las dos áreas con que nace el torneo, por `id`."""
    return db_session.scalars(select(Area).where(Area.tournament_id == category["tournament_id"]).order_by(Area.id)).all()


@pytest.fixture()
def queue(client):
    def _queue(area_id):
        resp = client.get(f"/api/v1/areas/{area_id}/queue")
        assert resp.status_code == 200, resp.text
        return resp.json()

    return _queue


def starts(rows: list[dict]) -> dict[int, str | None]:
    return {row["id"]: row["estimated_start_at"] for row in rows}
