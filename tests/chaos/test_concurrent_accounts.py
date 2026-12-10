"""Modo caos de las cuentas (0.13.0), solo contra Postgres como el resto de `tests/chaos/`: el doble clic de la
inscripción pública y los primeros requests de una cuenta nueva a la vez."""

import pytest
from sqlalchemy import func, select

from app.models import Account, Registration
from tests.account_scene import ACCOUNT, create_my_athlete
from tests.chaos.test_concurrent_requests import assert_consistent, assert_exactly_one_success, assert_no_crash, burst
from tests.conftest import database_is_sqlite

pytestmark = [
    pytest.mark.chaos,
    pytest.mark.skipif(database_is_sqlite(), reason="las carreras solo se ven con Postgres (DATABASE_URL)"),
]


def test_same_public_registration_at_once(client, db_session, club, category, account_headers):
    headers = account_headers()
    athlete = create_my_athlete(client, headers, club)

    results = burst(client, "POST", f"{ACCOUNT}/registrations", headers=headers, json={"athlete_id": athlete["id"], "category_id": category["id"]})

    assert_exactly_one_success(results, 201)
    assert db_session.scalar(select(func.count()).select_from(Registration)) == 1
    assert_consistent(db_session)


def test_first_requests_of_a_new_account_at_once(client, db_session, account_headers):
    results = burst(client, "GET", ACCOUNT, headers=account_headers("uid-nuevo"))

    assert_no_crash(results)
    assert set(results) == {200}
    assert db_session.scalar(select(func.count()).select_from(Account)) == 1


def test_weight_change_at_once_with_a_registration(client, db_session, club, category, account_headers):
    """El `PATCH` de peso y la inscripción a la vez: nunca queda inscrito un atleta que ya no encaja."""
    from app.models import Athlete
    from tests.chaos.test_concurrent_requests import burst_mixed

    headers = account_headers()
    athlete = create_my_athlete(client, headers, club)
    registration = (
        "POST", f"{ACCOUNT}/registrations", {"headers": headers, "json": {"athlete_id": athlete["id"], "category_id": category["id"]}}
    )
    heavier = ("PATCH", f"{ACCOUNT}/athletes/{athlete['id']}", {"headers": headers, "params": {"confirm_withdrawal": True}, "json": {"weight_kg": 50}})

    assert_no_crash(burst_mixed(client, [registration, heavier] * 4))

    db_session.expire_all()
    assert db_session.get(Athlete, athlete["id"]).weight_kg == 50
    assert db_session.scalar(select(func.count()).select_from(Registration)) == 0
