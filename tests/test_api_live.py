"""Áreas (tatamis), cola de combates por área, marcador en vivo y la pantalla pública (foto con ETag y stream SSE)."""

import json
import threading
import time

import pytest

from app.api import live
from app.schemas import LiveBoardRead
from app.services.live_board import board_events

RED = "#E53935"
BLUE = "#1E88E5"


@pytest.fixture()
def semifinals(client, club, category, register_n_athletes, generate_bracket):
    """Torneo en curso con 4 inscritos: devuelve (semifinal 1, semifinal 2, final)."""
    register_n_athletes(client, club, category, 4)
    matches = generate_bracket(client, category).json()["matches"]
    first, second = sorted((m for m in matches if m["round_number"] == 1), key=lambda m: m["slot"])
    [final] = [m for m in matches if m["round_number"] == 2]
    return first, second, final


def _create_area(client, tournament_id, name="Tatami 1", color=RED):
    return client.post(f"/api/v1/tournaments/{tournament_id}/areas", json={"name": name, "color": color})


def _queue(client, area_id, *matches):
    return client.put(f"/api/v1/areas/{area_id}/matches", json={"match_ids": [m["id"] for m in matches]})


def _live(client, match, red, blue, round_number=1):
    return client.put(
        f"/api/v1/matches/{match['id']}/live",
        json={"round_number": round_number, "red_points": red, "blue_points": blue},
    )


@pytest.fixture()
def area(client, category):
    return _create_area(client, category["tournament_id"]).json()


# --- Áreas -----------------------------------------------------------------------------------------------------------


def test_create_area_returns_it_with_its_color(client, tournament):
    resp = _create_area(client, tournament["id"], "Tatami 1", "#1e88e5")

    assert resp.status_code == 201
    assert resp.json() == {"id": resp.json()["id"], "tournament_id": tournament["id"], "name": "Tatami 1", "color": "#1e88e5"}


@pytest.mark.parametrize("color", ["red", "#12345", "#1234567", "1E88E5"])
def test_area_color_must_be_hex_rrggbb(client, tournament, color):
    assert _create_area(client, tournament["id"], color=color).status_code == 422


def test_area_name_cannot_repeat_in_the_tournament(client, tournament):
    _create_area(client, tournament["id"], "Tatami 1")

    resp = _create_area(client, tournament["id"], "Tatami 1")

    assert resp.status_code == 409


def test_update_area_changes_only_what_is_sent(client, tournament):
    area = _create_area(client, tournament["id"]).json()

    resp = client.patch(f"/api/v1/areas/{area['id']}", json={"color": BLUE})

    assert resp.status_code == 200
    assert (resp.json()["name"], resp.json()["color"]) == ("Tatami 1", BLUE)


def test_update_area_to_a_taken_name_is_409(client, tournament):
    _create_area(client, tournament["id"], "Tatami 1")
    second = _create_area(client, tournament["id"], "Tatami 2").json()

    assert client.patch(f"/api/v1/areas/{second['id']}", json={"name": "Tatami 1"}).status_code == 409


def test_delete_area_without_matches(client, tournament):
    area = _create_area(client, tournament["id"]).json()

    assert client.delete(f"/api/v1/areas/{area['id']}").status_code == 204
    assert client.delete(f"/api/v1/areas/{area['id']}").status_code == 404


def test_delete_area_with_matches_is_409(client, semifinals, area):
    _queue(client, area["id"], semifinals[0])

    assert client.delete(f"/api/v1/areas/{area['id']}").status_code == 409


def test_areas_cannot_change_once_the_tournament_finished(client, tournament, set_tournament_status):
    area = _create_area(client, tournament["id"]).json()
    set_tournament_status(client, tournament["id"], "finished")

    assert _create_area(client, tournament["id"], "Tatami 2").status_code == 409
    assert client.patch(f"/api/v1/areas/{area['id']}", json={"color": BLUE}).status_code == 409
    assert client.delete(f"/api/v1/areas/{area['id']}").status_code == 409


def test_areas_need_a_token(anon_client, tournament):
    assert _create_area(anon_client, tournament["id"]).status_code == 401


# --- Cola de cada área -------------------------------------------------------------------------------------------------


def test_queue_assigns_area_and_order(client, semifinals, area):
    first, second, final = semifinals

    resp = _queue(client, area["id"], second, first, final)

    assert resp.status_code == 200
    assert [(m["id"], m["area_id"], m["area_order"]) for m in resp.json()] == [
        (second["id"], area["id"], 1),
        (first["id"], area["id"], 2),
        (final["id"], area["id"], 3),
    ]
    assert client.get(f"/api/v1/matches/{first['id']}").json()["area_order"] == 2


def test_queue_moves_matches_from_another_area_and_unassigns_the_missing(client, category, semifinals, area):
    first, second, _ = semifinals
    other = _create_area(client, category["tournament_id"], "Tatami 2").json()
    _queue(client, area["id"], first, second)

    _queue(client, other["id"], second)

    assert client.get(f"/api/v1/matches/{second['id']}").json()["area_id"] == other["id"]
    _queue(client, area["id"])
    assert client.get(f"/api/v1/matches/{first['id']}").json()["area_id"] is None


def test_queue_with_a_match_of_another_tournament_is_422(client, semifinals, area):
    resp = client.put(f"/api/v1/areas/{area['id']}/matches", json={"match_ids": [semifinals[0]["id"], 999]})

    assert resp.status_code == 422
    assert "999" in resp.json()["detail"]


def test_queue_with_a_repeated_match_is_422(client, semifinals, area):
    assert _queue(client, area["id"], semifinals[0], semifinals[0]).status_code == 422


def test_queue_needs_the_tournament_in_progress(client, tournament):
    area = _create_area(client, tournament["id"]).json()

    assert client.put(f"/api/v1/areas/{area['id']}/matches", json={"match_ids": []}).status_code == 409


def test_a_live_match_cannot_leave_its_area(client, category, semifinals, area):
    first, second, _ = semifinals
    _queue(client, area["id"], first, second)
    _live(client, first, 0, 0)
    other = _create_area(client, category["tournament_id"], "Tatami 2").json()

    assert _queue(client, area["id"], second).status_code == 409
    assert _queue(client, other["id"], first).status_code == 409
    assert _queue(client, area["id"], second, first).status_code == 200  # reordenar dentro del área sí


# --- Marcador en vivo --------------------------------------------------------------------------------------------------


def test_live_score_puts_the_match_in_progress(client, semifinals, area):
    first = semifinals[0]
    _queue(client, area["id"], first)

    resp = _live(client, first, 3, 3)

    assert resp.status_code == 200
    assert resp.json()["live"] == {"round_number": 1, "red_points": 3, "blue_points": 3}


def test_live_score_needs_an_area(client, semifinals):
    resp = _live(client, semifinals[0], 0, 0)

    assert resp.status_code == 409
    assert "área" in resp.json()["detail"]


def test_only_one_live_match_per_area(client, semifinals, area):
    first, second, _ = semifinals
    _queue(client, area["id"], first, second)
    _live(client, first, 0, 0)

    resp = _live(client, second, 0, 0)

    assert resp.status_code == 409
    assert "Tatami 1" in resp.json()["detail"]


def test_live_score_must_be_for_the_next_round(client, semifinals, area):
    first = semifinals[0]
    _queue(client, area["id"], first)

    assert _live(client, first, 1, 0, round_number=2).status_code == 409


def test_live_score_on_a_match_without_both_athletes_is_400(client, semifinals, area):
    final = semifinals[2]
    _queue(client, area["id"], final)

    assert _live(client, final, 0, 0).status_code == 400


@pytest.mark.parametrize("points", [-1, 1000])
def test_live_points_out_of_range_are_422(client, semifinals, area, points):
    _queue(client, area["id"], semifinals[0])

    assert _live(client, semifinals[0], points, 0).status_code == 422


def test_closing_a_round_restarts_the_live_score_for_the_next_one(client, semifinals, area, score_rounds):
    first = semifinals[0]
    _queue(client, area["id"], first)
    _live(client, first, 7, 4)

    score_rounds(client, first["id"], (7, 4))

    assert client.get(f"/api/v1/matches/{first['id']}").json()["live"] == {"round_number": 2, "red_points": 0, "blue_points": 0}
    assert _live(client, first, 2, 1, round_number=2).status_code == 200


def test_finishing_the_match_turns_the_live_score_off(client, semifinals, area, score_rounds):
    first = semifinals[0]
    _queue(client, area["id"], first)
    _live(client, first, 0, 0)

    score_rounds(client, first["id"], (7, 4), (9, 1))

    match = client.get(f"/api/v1/matches/{first['id']}").json()
    assert (match["status"], match["live"]) == ("finished", None)
    assert _live(client, first, 0, 0, round_number=3).status_code == 409


def test_a_forfeit_turns_the_live_score_off(client, semifinals, area):
    first = semifinals[0]
    _queue(client, area["id"], first)
    _live(client, first, 0, 0)

    resp = client.post(f"/api/v1/matches/{first['id']}/forfeit", json={"athlete_id": first["athlete_red_id"]})

    assert resp.json()["live"] is None


def test_delete_live_score_frees_the_area(client, semifinals, area):
    first, second, _ = semifinals
    _queue(client, area["id"], first, second)
    _live(client, first, 2, 0)

    resp = client.delete(f"/api/v1/matches/{first['id']}/live")

    assert resp.status_code == 200
    assert resp.json()["live"] is None
    assert _live(client, second, 0, 0).status_code == 200


def test_live_score_needs_a_token(anon_client, semifinals):
    assert _live(anon_client, semifinals[0], 0, 0).status_code == 401


# --- Pantalla: foto con ETag -------------------------------------------------------------------------------------------


def test_board_shows_each_area_with_its_live_match_and_queue(client, anon_client, semifinals, area):
    first, second, final = semifinals
    _queue(client, area["id"], first, second, final)
    _live(client, first, 5, 2)

    resp = anon_client.get(f"/api/v1/tournaments/{area['tournament_id']}/live")

    assert resp.status_code == 200
    [board_area] = resp.json()["areas"]
    assert (board_area["name"], board_area["color"]) == ("Tatami 1", RED)
    current = board_area["current_match"]
    assert (current["id"], current["live"]["red_points"], current["live"]["blue_points"]) == (first["id"], 5, 2)
    assert current["athlete_red_name"] and current["athlete_red_club_name"] == "Dojang Central"
    assert (current["bracket_name"], current["bracket_rounds"], current["rounds_to_win"]) == (
        "Principiantes · Cadete · Masculino · 37.1–41 kg",
        2,
        2,
    )
    assert [m["id"] for m in board_area["next_matches"]] == [second["id"], final["id"]]


def test_board_leaves_out_matches_already_decided(client, anon_client, semifinals, area, score_rounds):
    first, second, _ = semifinals
    _queue(client, area["id"], first, second)
    score_rounds(client, first["id"], (7, 4), (9, 1))

    board = anon_client.get(f"/api/v1/tournaments/{area['tournament_id']}/live").json()

    assert board["areas"][0]["current_match"] is None
    assert [m["id"] for m in board["areas"][0]["next_matches"]] == [second["id"]]


def test_board_answers_304_while_nothing_changes(client, anon_client, semifinals, area):
    _queue(client, area["id"], semifinals[0])
    url = f"/api/v1/tournaments/{area['tournament_id']}/live"
    etag = anon_client.get(url).headers["etag"]

    unchanged = anon_client.get(url, headers={"If-None-Match": etag})
    _live(client, semifinals[0], 1, 0)
    changed = anon_client.get(url, headers={"If-None-Match": etag})

    assert (unchanged.status_code, unchanged.content) == (304, b"")
    assert changed.status_code == 200
    assert changed.headers["etag"] != etag


def test_board_of_a_draft_tournament_is_only_for_the_admin(client, anon_client, draft_tournament):
    url = f"/api/v1/tournaments/{draft_tournament['id']}/live"

    assert anon_client.get(url).status_code == 404
    assert anon_client.get(f"{url}/stream").status_code == 404
    assert client.get(url).json()["areas"] == []


def test_board_of_an_unknown_tournament_is_404(anon_client):
    assert anon_client.get("/api/v1/tournaments/999/live").status_code == 404


# --- Eventos del stream ------------------------------------------------------------------------------------------------


def _board(client, tournament_id):
    return LiveBoardRead.model_validate(client.get(f"/api/v1/tournaments/{tournament_id}/live").json())


def test_events_send_only_the_score_when_only_the_points_changed(client, semifinals, area):
    first = semifinals[0]
    _queue(client, area["id"], first, semifinals[1])
    _live(client, first, 0, 0)
    before = _board(client, area["tournament_id"])

    _live(client, first, 2, 0)
    events = board_events(before, _board(client, area["tournament_id"]))

    assert [(e.name, e.data) for e in events] == [
        ("score", {"area_id": area["id"], "match_id": first["id"], "round_number": 1, "red_points": 2, "blue_points": 0})
    ]


def test_events_send_the_whole_area_when_its_queue_changes(client, semifinals, area):
    first, second, _ = semifinals
    _queue(client, area["id"], first)
    before = _board(client, area["tournament_id"])

    _queue(client, area["id"], first, second)
    [event] = board_events(before, _board(client, area["tournament_id"]))

    assert event.name == "area"
    assert [m["id"] for m in event.data["next_matches"]] == [first["id"], second["id"]]


def test_events_send_a_snapshot_first_and_when_the_areas_change(client, category, area):
    before = _board(client, category["tournament_id"])
    _create_area(client, category["tournament_id"], "Tatami 2")

    assert [e.name for e in board_events(None, before)] == ["snapshot"]
    assert [e.name for e in board_events(before, _board(client, category["tournament_id"]))] == ["snapshot"]
    assert board_events(before, before) == []


def _parse_sse(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if not line.startswith(":"))
        if "event" in fields:
            events.append((fields["event"], json.loads(fields["data"])))
    return events


def test_stream_sends_the_snapshot_and_then_each_point(client, anon_client, semifinals, area, monkeypatch):
    first = semifinals[0]
    _queue(client, area["id"], first)
    monkeypatch.setattr(live, "CHANGE_CHECK_SECONDS", 0.02)
    monkeypatch.setattr(live, "STREAM_MAX_SECONDS", 1.5)
    received = {}

    def read_stream():
        received["response"] = anon_client.get(f"/api/v1/tournaments/{area['tournament_id']}/live/stream")

    reader = threading.Thread(target=read_stream)
    reader.start()
    time.sleep(0.4)
    _live(client, first, 0, 0)
    time.sleep(0.3)
    _live(client, first, 1, 0)
    reader.join(timeout=10)

    response = received["response"]
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "retry: 3000" in response.text
    events = _parse_sse(response.text)
    assert [name for name, _ in events] == ["snapshot", "area", "score"]
    assert events[1][1]["current_match"]["id"] == first["id"]
    assert (events[2][1]["red_points"], events[2][1]["blue_points"]) == (1, 0)
