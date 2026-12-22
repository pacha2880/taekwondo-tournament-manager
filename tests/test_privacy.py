import json
import re

from app.services import live_stream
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


def _json_or_sse_event_data(resp):
    if resp.headers["content-type"].startswith("text/event-stream"):
        return [json.loads(line[len("data: ") :]) for line in resp.text.splitlines() if line.startswith("data: ")]
    return resp.json()


def test_public_endpoints_never_return_sensitive_fields_of_athletes_who_may_be_minors(
    client, anon_client, club, category, register_n_athletes, generate_bracket, db_session, monkeypatch
):
    stream_sends_the_snapshot_and_closes = 0
    monkeypatch.setattr(live_stream, "STREAM_MAX_SECONDS", stream_sends_the_snapshot_and_closes)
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
        exposed = SENSITIVE_FIELDS & set(_keys(_json_or_sse_event_data(resp)))
        assert not exposed, f"{path} devuelve datos personales: {sorted(exposed)}"


def test_public_registrants_show_the_weigh_in_result_but_never_the_weights_nor_a_failed_first_weigh_in(
    client, anon_client, club, category, register_n_athletes, set_tournament_status
):
    registrations = register_n_athletes(client, club, category, 4)
    set_tournament_status(client, category["tournament_id"], "weigh_in")
    first_weight_later_decision_and_public_status = [
        (40, None, "cleared"), (45, None, "pending"), (45, "second-weigh-in", "pending"), (45, "disqualify", "disqualified")
    ]
    for registration, (weight, decision, _public_status) in zip(
        registrations, first_weight_later_decision_and_public_status
    ):
        client.post(f"/api/v1/registrations/{registration['id']}/weigh-in", json={"weight_kg": weight})
        if decision:
            client.post(f"/api/v1/registrations/{registration['id']}/{decision}")

    registrants = {r["athlete_id"]: r for r in anon_client.get(f"/api/v1/categories/{category['id']}/registrants").json()}

    assert [registrants[r["athlete"]["id"]]["weigh_in_status"] for r in registrations] == [
        status for *_, status in first_weight_later_decision_and_public_status
    ]
    assert not any({"first_weight_kg", "second_weight_kg", "weight_kg"} & r.keys() for r in registrants.values())
