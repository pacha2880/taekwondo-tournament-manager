"""Modo caos, bandeja de correos: dos vueltas del vigilante a la vez no mandan el mismo correo. Solo contra Postgres
(`FOR UPDATE SKIP LOCKED` no existe en SQLite).

    DATABASE_URL=postgresql+psycopg://taekwondo:taekwondo@localhost:5432/taekwondo_test .venv/bin/pytest -m chaos -q
"""

import datetime
import threading
import time
from collections import Counter

import pytest
from sqlalchemy import select

from app.models import OutboxEmail, OutboxStatus
from app.services.mailer import enqueue, send_pending
from tests.conftest import database_is_sqlite

pytestmark = [
    pytest.mark.chaos,
    pytest.mark.skipif(database_is_sqlite(), reason="las carreras solo se ven con Postgres (DATABASE_URL)"),
]

NOW = datetime.datetime(2026, 12, 10, 12, 0, tzinfo=datetime.timezone.utc)
EMAILS = 12
LAPS = 4


class CountingMailer:
    def __init__(self):
        self.sent = Counter()
        self._lock = threading.Lock()

    def send(self, to, subject, body):
        time.sleep(0.01)  # da tiempo a que las otras vueltas lleguen al mismo correo
        with self._lock:
            self.sent[to] += 1


def test_varias_vueltas_simultaneas_no_duplican_envios(_test_db, tournament):
    with _test_db() as db:
        for n in range(EMAILS):
            enqueue(db, tournament["id"], f"{n}@correo.test", "A", "cuerpo", None, NOW, mailer_configured=True)
        db.commit()
    mailer = CountingMailer()
    barrier = threading.Barrier(LAPS)
    errors = []

    def lap():
        barrier.wait()
        try:
            with _test_db() as db:
                send_pending(db, mailer, NOW)
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=lap) for _ in range(LAPS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert set(mailer.sent.values()) == {1} and len(mailer.sent) == EMAILS, mailer.sent
    with _test_db() as db:
        assert {e.status for e in db.scalars(select(OutboxEmail))} == {OutboxStatus.SENT}
