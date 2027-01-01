from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models import Category, Gender
from app.services.eligibility import category_mismatch, weight_mismatch


@pytest.fixture()
def registration(client, athlete, category):
    resp = client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})
    return resp.json()


@pytest.fixture()
def weigh_in_registration(client, registration, tournament, set_tournament_status):
    set_tournament_status(client, tournament["id"], "weigh_in")
    return registration


@pytest.fixture()
def festival_registration(client, club, tournament, db_session, set_tournament_status):
    festival = db_session.scalars(
        select(Category).where(
            Category.tournament_id == tournament["id"], Category.age_label == "Festival", Category.gender == Gender.MALE
        )
    ).one()
    kid = client.post(
        "/api/v1/athletes",
        json={
            "name": "Beto Chico", "ci": "9990001", "birth_date": "2018-01-01", "gender": "male",
            "grade": "kup_10", "weight_kg": 25, "club_id": club["id"],
        },
    ).json()
    resp = client.post("/api/v1/registrations", json={"athlete_id": kid["id"], "category_id": festival.id})
    assert resp.status_code == 201
    set_tournament_status(client, tournament["id"], "weigh_in")
    return resp.json()


def _url(registration, action="weigh-in"):
    return f"/api/v1/registrations/{registration['id']}/{action}"


def _weigh(client, registration, weight):
    return client.post(_url(registration), json={"weight_kg": weight})


def _all_actions(client, registration, weight):
    return (
        _weigh(client, registration, weight),
        client.post(_url(registration, "second-weigh-in")),
        client.post(_url(registration, "disqualify")),
        client.delete(_url(registration)),
    )


def test_weigh_in_needs_a_token_the_tournament_in_weigh_in_and_an_existing_registration(
    client, anon_client, registration, tournament, set_tournament_status
):
    assert registration["weigh_in_status"] == "pending"
    assert registration["first_weight_kg"] is None
    assert registration["second_weight_kg"] is None
    for resp in _all_actions(anon_client, registration, 40):
        assert resp.status_code == 401
    for resp in _all_actions(client, registration, 40.5):
        assert resp.status_code == 409
        assert resp.json()["detail"] == "El pesaje solo se carga con el torneo en pesaje"

    set_tournament_status(client, tournament["id"], "weigh_in")

    for resp in _all_actions(client, {"id": 999}, 40):
        assert resp.status_code == 404


def test_the_first_weight_clears_within_inclusive_limits_and_otherwise_waits_for_the_admin(client, weigh_in_registration):
    for action in ("second-weigh-in", "disqualify"):
        resp = client.post(_url(weigh_in_registration, action))
        assert resp.status_code == 409
        assert resp.json()["detail"] == "No se puede hacer esto: el atleta todavía no se pesó"
    for weight in (40.55, 0, -1, 300.1, 400):
        assert _weigh(client, weigh_in_registration, weight).status_code == 422, weight
    undoing_a_pending_weigh_in_changes_nothing = client.delete(_url(weigh_in_registration))
    assert undoing_a_pending_weigh_in_changes_nothing.status_code == 200
    assert undoing_a_pending_weigh_in_changes_nothing.json()["weigh_in_status"] == "pending"

    inclusive_category_limits_without_tolerance = [
        (37.1, "cleared"), (41.0, "cleared"), (37.0, "failed_first"), (41.1, "failed_first")
    ]
    for weight, status in inclusive_category_limits_without_tolerance:
        resp = _weigh(client, weigh_in_registration, weight)
        assert resp.status_code == 200
        assert (resp.json()["weigh_in_status"], resp.json()["first_weight_kg"]) == (status, weight)
        again_while_cleared_or_awaiting_the_admin = _weigh(client, weigh_in_registration, 40.0)
        assert again_while_cleared_or_awaiting_the_admin.status_code == 409
        if status == "cleared":
            assert again_while_cleared_or_awaiting_the_admin.json()["detail"] == "No se puede hacer esto: el atleta ya está habilitado"
        client.delete(_url(weigh_in_registration))


def test_second_weigh_in_clears_or_disqualifies_the_admin_can_disqualify_and_deleting_resets(
    client, weigh_in_registration
):
    _weigh(client, weigh_in_registration, 42.0)
    assert client.post(_url(weigh_in_registration, "second-weigh-in")).json()["weigh_in_status"] == "second_allowed"
    cleared = _weigh(client, weigh_in_registration, 41.0)
    assert (cleared.json()["weigh_in_status"], cleared.json()["first_weight_kg"], cleared.json()["second_weight_kg"]) == (
        "cleared", 42.0, 41.0
    )
    client.delete(_url(weigh_in_registration))

    _weigh(client, weigh_in_registration, 42.0)
    client.post(_url(weigh_in_registration, "second-weigh-in"))
    out = _weigh(client, weigh_in_registration, 41.5)
    assert (out.json()["weigh_in_status"], out.json()["second_weight_kg"]) == ("disqualified", 41.5)

    reset = client.delete(_url(weigh_in_registration))
    assert reset.status_code == 200
    assert (reset.json()["weigh_in_status"], reset.json()["first_weight_kg"], reset.json()["second_weight_kg"]) == (
        "pending", None, None
    )

    _weigh(client, weigh_in_registration, 36.0)
    disqualified = client.post(_url(weigh_in_registration, "disqualify"))
    assert disqualified.status_code == 200
    assert disqualified.json()["weigh_in_status"] == "disqualified"


def test_festival_needs_no_weigh_in(client, festival_registration):
    assert festival_registration["weigh_in_status"] == "not_required"
    for resp in _all_actions(client, festival_registration, 25):
        assert resp.status_code == 409
        assert resp.json()["detail"] == "Esta inscripción no necesita pesaje"


def test_category_mismatch_keeps_its_weight_messages(category, db_session):
    stored = db_session.get(Category, category["id"])
    athlete = SimpleNamespace(gender=stored.gender, weight_kg=30, grade=None, birth_date=None)
    assert category_mismatch(athlete, stored) == "El peso del atleta es menor al mínimo de la categoría"
    athlete.weight_kg = 50
    assert category_mismatch(athlete, stored) == "El peso del atleta es mayor al máximo de la categoría"
    assert weight_mismatch(40.5, stored) is None
