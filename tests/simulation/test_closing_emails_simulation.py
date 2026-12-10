"""Correos de cierre al azar por semilla (las mismas SIM_SEEDS / SIM_SEED del simulador de torneos)."""

import datetime
import random

import pytest

from app.models import Account, Athlete
from app.services import closing_emails
from app.services.mailer import MailerError
from tests.simulation.closing_emails import ClosingEmailsSimulation
from tests.simulation.test_simulation import seeds_to_run


class FlakyMailer:
    """Doble de Brevo: cada envío falla con probabilidad `fail_probability`."""

    def __init__(self, seed: int):
        self.rng = random.Random(f"flaky-{seed}")
        self.fail_probability = 0.0
        self.sent = []

    def send(self, to, subject, body):
        if self.rng.random() < self.fail_probability:
            raise MailerError("Brevo respondió 503")
        self.sent.append((to, subject, body))


@pytest.mark.parametrize("seed", seeds_to_run())
def test_simulated_closing_emails_keep_every_invariant(seed, client, clock, db_session, _test_db, monkeypatch):
    def make_account(email, name, active):
        account = Account(firebase_uid=f"uid-{email}", email=email, name=name, is_active=active, created_at=datetime.datetime(2025, 10, 1))
        db_session.add(account)
        db_session.commit()
        return account.id

    def link_athlete(athlete_id, account_id):
        db_session.get(Athlete, athlete_id).account_id = account_id
        db_session.commit()

    def set_organizer(email):
        if email:
            monkeypatch.setenv("ORGANIZER_EMAIL", email)
        else:
            monkeypatch.delenv("ORGANIZER_EMAIL", raising=False)

    def run_lap(mailer):
        closing_emails.run_once(_test_db, mailer, clock.utc_now())

    simulation = ClosingEmailsSimulation(seed, client, clock, make_account, link_athlete, run_lap, FlakyMailer(seed), set_organizer)
    try:
        simulation.run()
    except AssertionError as exc:
        raise AssertionError(f"{exc}\nReproducir: SIM_SEED={seed} .venv/bin/pytest tests/simulation/test_closing_emails_simulation.py -q") from exc
