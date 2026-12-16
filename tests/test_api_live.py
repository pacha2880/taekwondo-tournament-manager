"""Tabla «Pantalla en vivo (`/live`)» de la 0.11.0 (docs/BACKLOG.md). El número es la fila de la tabla.

Los casos 9 y 10 (caché de eventos compartida) se prueban sobre `live_board`; el 11 (carga) es el script
`scripts/load_test_live.py`, fuera de la suite.
"""

import json
import threading
import time

from app.api import live
from app.models import Area, Match, MatchStatus, Tournament, TournamentStatus
from app.services import live_board
from tests.schedule_fixtures import *  # noqa: F403 (fixtures)
from tests.schedule_fixtures import SENSITIVE_FIELDS, iso, keys_of, place_in_queue, set_start


def _live_url(tournament_id):
    return f"/api/v1/tournaments/{tournament_id}/live"


def _parse_sse(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if not line.startswith(":"))
        if "event" in fields:
            events.append((fields["event"], json.loads(fields["data"])))
    return events


def _snapshot(_test_db, tournament_id):
    return live_board.get_snapshot(tournament_id, _test_db)


def test_casos_1_5_y_7_la_foto_trae_el_torneo_y_cada_area_sin_combates_antes_de_iniciar(
    client, anon_client, tournament, areas
):
    url = _live_url(tournament["id"])
    resp = anon_client.get(url)
    body = resp.json()

    assert (body["tournament_id"], body["tournament_name"], body["status"]) == (tournament["id"], tournament["name"], "registration_open")
    assert [(a["id"], a["name"], a["color"]) for a in body["areas"]] == [(a.id, a.name, a.color) for a in areas]
    assert [(a["current_match"], a["next_matches"]) for a in body["areas"]] == [(None, []), (None, [])]  # caso 7

    client.post("/api/v1/clubs", json={"name": "Otro club"})  # caso 5: un commit ajeno no cambia el etag

    assert anon_client.get(url, headers={"If-None-Match": resp.headers["etag"]}).status_code == 304


def test_casos_2_a_5_y_12_combate_en_curso_cola_por_numero_rounds_cargados_etag_y_sin_datos_personales(
    client, anon_client, db_session, semifinals, areas, category, score_rounds, monkeypatch
):
    first, second, final = semifinals
    place_in_queue(db_session, areas[0].id, second["id"], first["id"], final["id"])
    set_start(db_session, category["tournament_id"])
    url = _live_url(category["tournament_id"])
    resp = anon_client.get(url)
    area = resp.json()["areas"][0]
    etag = resp.headers["etag"]

    assert area["current_match"] is None
    assert [(m["id"], m["phase"], m["estimated_start_at"]) for m in area["next_matches"]] == [  # caso 3
        (second["id"], "pending", iso(13, 0)),
        (first["id"], "pending", iso(13, 10)),
        (final["id"], "pending", iso(13, 20)),
    ]
    same = anon_client.get(url, headers={"If-None-Match": etag})
    assert (same.status_code, same.content) == (304, b"")  # caso 5

    score_rounds(client, first["id"], (5, 1))
    score_rounds(client, second["id"], (5, 1))
    changed = anon_client.get(url, headers={"If-None-Match": etag})
    area = changed.json()["areas"][0]

    assert changed.status_code == 200 and changed.headers["etag"] != etag
    # Caso 2: el combate en curso es el primero de la cola que tiene rounds.
    assert area["current_match"]["id"] == second["id"]
    assert [m["id"] for m in area["next_matches"]] == [first["id"], final["id"]]
    # Caso 4: no hay marcador en vivo, solo los rounds cargados.
    assert "live" not in set(keys_of(changed.json()))
    assert [(r["round_number"]) for r in area["current_match"]["round_scores"]] == [1]

    db_session.get(Match, first["id"]).status = MatchStatus.FINISHED  # caso 3: los terminados no están en la cola
    db_session.commit()
    assert [m["id"] for m in anon_client.get(url).json()["areas"][0]["next_matches"]] == [final["id"]]

    # Caso 12: ni la foto ni el stream traen datos personales.
    monkeypatch.setattr(live, "STREAM_MAX_SECONDS", 0)  # el stream manda la foto y se cierra
    photo = anon_client.get(url).json()
    streamed = [data for _, data in _parse_sse(anon_client.get(f"{url}/stream").text)]

    assert streamed and not SENSITIVE_FIELDS & (set(keys_of(photo)) | set(keys_of(streamed)))


def test_caso_6_un_torneo_en_preparacion_sin_token_o_inexistente_es_404_y_un_id_inexistente_se_recuerda(
    client, anon_client, draft_tournament, monkeypatch
):
    calls = []
    real = live_board.build_board
    monkeypatch.setattr(live_board, "build_board", lambda *args: calls.append(args) or real(*args))

    first = anon_client.get(_live_url(99999))
    second = anon_client.get(_live_url(99999))

    # Un id inexistente no consulta la base otra vez en la misma versión.
    assert (first.status_code, second.status_code, len(calls)) == (404, 404, 1)
    url = _live_url(draft_tournament["id"])
    assert anon_client.get(url).status_code == 404
    assert anon_client.get(f"{url}/stream").status_code == 404
    assert client.get(url).status_code == 200


# Caso 8: eventos del stream


def test_caso_8_el_stream_manda_el_snapshot_y_luego_solo_el_area_del_combate_que_cambio(
    client, db_session, _test_db, anon_client, semifinals, areas, category, score_rounds, monkeypatch
):
    first, second, _ = semifinals
    place_in_queue(db_session, areas[0].id, first["id"])
    place_in_queue(db_session, areas[1].id, second["id"])
    before = _snapshot(_test_db, category["tournament_id"])
    monkeypatch.setattr(live, "CHANGE_CHECK_SECONDS", 0.02)
    monkeypatch.setattr(live, "STREAM_MAX_SECONDS", 1.5)
    received = {}

    def read_stream():
        received["response"] = anon_client.get(f"{_live_url(category['tournament_id'])}/stream")

    reader = threading.Thread(target=read_stream)
    reader.start()
    time.sleep(0.4)
    score_rounds(client, first["id"], (5, 1))
    reader.join(timeout=10)

    response = received["response"]
    assert response.headers["content-type"].startswith("text/event-stream")
    events = _parse_sse(response.text)
    assert [name for name, _ in events] == ["snapshot", "area"]
    assert events[1][1]["current_match"]["id"] == first["id"]
    after = _snapshot(_test_db, category["tournament_id"])
    [event] = live_board.events_between(category["tournament_id"], before, after)
    assert event.name == "area" and json.loads(event.data)["id"] == areas[0].id


def _commit_and_snapshot(db_session, _test_db, tournament_id, name):
    db_session.add(Area(tournament_id=tournament_id, name=name, color="#FB8C00"))
    db_session.commit()
    return _snapshot(_test_db, tournament_id)


def test_casos_8_9_y_10_snapshot_completo_al_conectar_al_cambiar_areas_o_estado_y_al_quedar_atras_de_la_cache(
    db_session, _test_db, category, monkeypatch
):
    tournament_id = category["tournament_id"]

    def assert_full_snapshot(previous, current):
        [event] = live_board.events_between(tournament_id, previous, current)
        assert event.name == "snapshot" and json.loads(event.data) == current.board.model_dump(mode="json")

    before = _snapshot(_test_db, tournament_id)
    assert_full_snapshot(None, before)  # el primer evento de quien conecta
    created = _commit_and_snapshot(db_session, _test_db, tournament_id, "Área 3")
    db_session.delete(db_session.get(Area, created.board.areas[-1].id))
    db_session.commit()
    deleted = _snapshot(_test_db, tournament_id)
    db_session.get(Tournament, tournament_id).stored_status = TournamentStatus.FINISHED
    db_session.commit()
    finished = _snapshot(_test_db, tournament_id)
    for previous, current in ((before, created), (created, deleted), (deleted, finished)):
        assert_full_snapshot(previous, current)

    # Caso 9: los eventos se calculan una vez por par de versiones y se comparten.
    calls = []
    real = live_board.board_events
    monkeypatch.setattr(live_board, "board_events", lambda *args: calls.append(args) or real(*args))
    newer = _commit_and_snapshot(db_session, _test_db, tournament_id, "Área 4")
    first_client = live_board.events_between(tournament_id, finished, newer)
    second_client = live_board.events_between(tournament_id, finished, newer)
    assert len(calls) == 1
    assert first_client is second_client

    # Caso 10: un cliente que quedó atrás de la caché recibe el snapshot.
    monkeypatch.setattr(live_board, "HISTORY_SIZE", 2)
    _commit_and_snapshot(db_session, _test_db, tournament_id, "Área 5")
    newest = _commit_and_snapshot(db_session, _test_db, tournament_id, "Área 6")
    assert_full_snapshot(finished, newest)
