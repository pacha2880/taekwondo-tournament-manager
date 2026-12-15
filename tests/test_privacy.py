"""Ningún endpoint público devuelve datos personales de los atletas (hay menores)."""

import json
import re

import pytest
from app.api import live
from app.models import Area, Bracket, Category, Match
from tests.test_api_auth import OPTIONAL_TOKEN_ENDPOINTS, PUBLIC_ENDPOINTS
from tests.test_api_poomsae_scores import enroll, make_poomsae_category

SENSITIVE_FIELDS = {"birth_date", "weight_kg", "first_weight_kg", "second_weight_kg", "ci", "height_cm"}


def _keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from _keys(item)


def _body(resp):
    """El JSON de la respuesta; de un stream SSE, el `data` de cada evento."""
    if resp.headers["content-type"].startswith("text/event-stream"):
        return [json.loads(line[len("data: ") :]) for line in resp.text.splitlines() if line.startswith("data: ")]
    return resp.json()


def test_public_endpoints_never_return_sensitive_athlete_fields(
    client, anon_client, club, category, register_n_athletes, generate_bracket, db_session, monkeypatch
):
    monkeypatch.setattr(live, "STREAM_MAX_SECONDS", 0)  # el stream manda la foto y se cierra
    register_n_athletes(client, club, category, 2)
    bracket = generate_bracket(client, category).json()
    exhibition = Bracket(tournament_id=category["tournament_id"], name="Exhibición 1", size=2)
    db_session.add(exhibition)
    db_session.commit()
    area = db_session.query(Area).filter_by(tournament_id=category["tournament_id"]).first()
    first = db_session.get(Match, bracket["matches"][0]["id"])
    first.area_id, first.queue_position = area.id, 1
    db_session.commit()
    path_values = {
        "area_id": area.id,
        "athlete_id": first.athlete_red_id,
        "club_id": club["id"],
        "tournament_id": category["tournament_id"],
        "category_id": category["id"],
        "match_id": bracket["matches"][0]["id"],
        "bracket_id": exhibition.id,
    }

    poomsae = make_poomsae_category(db_session, db_session.get(Category, category["id"]))
    enroll(db_session, club, poomsae, ["Ana"])

    for method, path in sorted(PUBLIC_ENDPOINTS | OPTIONAL_TOKEN_ENDPOINTS):
        if method != "GET":
            continue
        params = re.findall(r"\{(\w+)\}", path)
        missing = [p for p in params if p not in path_values]
        assert not missing, f"Agregar un valor de prueba para {missing} ({path})"
        values = {**path_values, "category_id": poomsae.id} if path.endswith("poomsae-ranking") else path_values
        resp = anon_client.get(path.format(**values))

        assert resp.status_code == 200, (path, resp.status_code)
        exposed = SENSITIVE_FIELDS & set(_keys(_body(resp)))
        assert not exposed, f"{path} devuelve datos personales: {sorted(exposed)}"


def test_public_registrants_show_the_weigh_in_status_but_never_the_weights(
    client, anon_client, club, category, register_n_athletes, set_tournament_status
):
    (registration,) = register_n_athletes(client, club, category, 1)
    set_tournament_status(client, category["tournament_id"], "weigh_in")
    client.post(f"/api/v1/registrations/{registration['id']}/weigh-in", json={"weight_kg": 40})

    (registrant,) = anon_client.get(f"/api/v1/categories/{category['id']}/registrants").json()

    assert registrant["weigh_in_status"] == "cleared"
    assert not {"first_weight_kg", "second_weight_kg", "weight_kg"} & registrant.keys()


@pytest.mark.parametrize(
    ("decision", "public_status"), [(None, "pending"), ("second-weigh-in", "pending"), ("disqualify", "disqualified")]
)
def test_public_registrants_hide_a_failed_first_weigh_in_until_there_is_a_result(
    client, anon_client, club, category, register_n_athletes, set_tournament_status, decision, public_status
):
    (registration,) = register_n_athletes(client, club, category, 1)
    set_tournament_status(client, category["tournament_id"], "weigh_in")
    client.post(f"/api/v1/registrations/{registration['id']}/weigh-in", json={"weight_kg": 45})
    if decision:
        client.post(f"/api/v1/registrations/{registration['id']}/{decision}")

    (registrant,) = anon_client.get(f"/api/v1/categories/{category['id']}/registrants").json()

    assert registrant["weigh_in_status"] == public_status
