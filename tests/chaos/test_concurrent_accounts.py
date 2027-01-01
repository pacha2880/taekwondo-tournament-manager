import pytest
from sqlalchemy import func, select

from app.services import accounts
from app.models import Account, Athlete, Registration
from app.services.eligibility import category_mismatch
from tests.account_scene import ACCOUNT, athlete_payload, create_my_athlete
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


def test_weight_patch_at_once_with_a_registration_never_leaves_registered_an_athlete_who_no_longer_fits(
    client, db_session, club, category, account_headers
):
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
    heavier_athlete = db_session.get(Athlete, athlete["id"])
    assert heavier_athlete.weight_kg == 50
    remaining = db_session.scalars(select(Registration)).all()
    assert len(remaining) <= 1
    assert all(category_mismatch(heavier_athlete, r.category) is None for r in remaining)


def test_new_athletes_at_once_never_pass_the_account_limit(client, db_session, club, account_headers, monkeypatch):
    limit = 2
    monkeypatch.setattr(accounts, "MAX_ATHLETES_PER_ACCOUNT", limit)
    headers = account_headers()
    create_my_athlete(client, headers, club, ci=None, has_no_ci=True)

    results = burst(client, "POST", f"{ACCOUNT}/athletes", headers=headers, json=athlete_payload(club["id"], ci=None, has_no_ci=True))

    assert_no_crash(results)
    assert sorted(results) == [201] + [422] * (len(results) - 1)
    assert db_session.scalar(select(func.count()).select_from(Athlete)) == limit
