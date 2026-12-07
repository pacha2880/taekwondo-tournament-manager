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


def test_caso_1_la_foto_trae_el_torneo_y_cada_area_por_id(anon_client, tournament, areas):
    body = anon_client.get(_live_url(tournament["id"])).json()

    assert (body["tournament_id"], body["tournament_name"], body["status"]) == (tournament["id"], tournament["name"], "registration_open")
    assert [(a["id"], a["name"], a["color"]) for a in body["areas"]] == [(a.id, a.name, a.color) for a in areas]
    assert all({"current_match", "next_matches"} <= a.keys() for a in body["areas"])


def test_caso_2_el_combate_en_curso_es_el_primero_de_la_cola_que_tiene_rounds(
    client, anon_client, db_session, semifinals, areas, category, score_rounds
):
    first, second, final = semifinals
    place_in_queue(db_session, areas[0].id, first["id"], second["id"], final["id"])
    url = _live_url(category["tournament_id"])
    assert anon_client.get(url).json()["areas"][0]["current_match"] is None

    score_rounds(client, second["id"], (5, 1))
    score_rounds(client, first["id"], (5, 1))
    area = anon_client.get(url).json()["areas"][0]

    assert area["current_match"]["id"] == first["id"]
    assert [m["id"] for m in area["next_matches"]] == [second["id"], final["id"]]


def test_caso_3_la_cola_pendiente_va_por_numero_con_fase_y_hora_estimada(
    anon_client, db_session, semifinals, areas, category
):
    first, second, final = semifinals
    place_in_queue(db_session, areas[0].id, second["id"], first["id"], final["id"])
    set_start(db_session, category["tournament_id"])

    area = anon_client.get(_live_url(category["tournament_id"])).json()["areas"][0]

    assert [(m["id"], m["phase"], m["estimated_start_at"]) for m in area["next_matches"]] == [
        (second["id"], "pending", iso(13, 0)),
        (first["id"], "pending", iso(13, 10)),
        (final["id"], "pending", iso(13, 20)),
    ]


def test_caso_3_los_terminados_no_estan_en_la_cola(anon_client, db_session, semifinals, areas, category):
    first, second, _ = semifinals
    place_in_queue(db_session, areas[0].id, first["id"], second["id"])
    db_session.get(Match, first["id"]).status = MatchStatus.FINISHED
    db_session.commit()

    area = anon_client.get(_live_url(category["tournament_id"])).json()["areas"][0]

    assert [m["id"] for m in area["next_matches"]] == [second["id"]]


def test_caso_4_no_hay_marcador_en_vivo_solo_los_rounds_cargados(
    client, anon_client, db_session, semifinals, areas, category, score_rounds
):
    first, _, _ = semifinals
    place_in_queue(db_session, areas[0].id, first["id"])
    score_rounds(client, first["id"], (5, 1))

    body = anon_client.get(_live_url(category["tournament_id"])).json()

    assert "live" not in set(keys_of(body))
    assert [(r["round_number"]) for r in body["areas"][0]["current_match"]["round_scores"]] == [1]


def test_caso_5_con_el_etag_y_sin_cambios_responde_304_y_tras_un_cambio_200_con_otro_etag(
    client, anon_client, db_session, semifinals, areas, category, score_rounds
):
    first, _, _ = semifinals
    place_in_queue(db_session, areas[0].id, first["id"])
    url = _live_url(category["tournament_id"])
    etag = anon_client.get(url).headers["etag"]

    same = anon_client.get(url, headers={"If-None-Match": etag})
    score_rounds(client, first["id"], (5, 1))
    changed = anon_client.get(url, headers={"If-None-Match": etag})

    assert (same.status_code, same.content) == (304, b"")
    assert changed.status_code == 200 and changed.headers["etag"] != etag


def test_caso_5_un_commit_ajeno_no_cambia_el_etag(client, anon_client, category):
    url = _live_url(category["tournament_id"])
    etag = anon_client.get(url).headers["etag"]
    client.post("/api/v1/clubs", json={"name": "Otro club"})

    assert anon_client.get(url, headers={"If-None-Match": etag}).status_code == 304


def test_caso_6_un_torneo_en_preparacion_sin_token_o_inexistente_es_404(client, anon_client, draft_tournament):
    url = _live_url(draft_tournament["id"])

    assert anon_client.get(url).status_code == 404
    assert anon_client.get(f"{url}/stream").status_code == 404
    assert anon_client.get(_live_url(99999)).status_code == 404
    assert client.get(url).status_code == 200


def test_caso_7_antes_de_iniciar_las_areas_no_tienen_combates(anon_client, tournament, areas):
    body = anon_client.get(_live_url(tournament["id"])).json()

    assert [(a["current_match"], a["next_matches"]) for a in body["areas"]] == [(None, []), (None, [])]


# Caso 8: eventos del stream


def test_caso_8_al_cargar_un_round_el_evento_es_solo_del_area_de_ese_combate(
    client, db_session, _test_db, semifinals, areas, category, score_rounds
):
    first, second, _ = semifinals
    place_in_queue(db_session, areas[0].id, first["id"])
    place_in_queue(db_session, areas[1].id, second["id"])
    before = _snapshot(_test_db, category["tournament_id"])

    score_rounds(client, first["id"], (5, 1))
    after = _snapshot(_test_db, category["tournament_id"])

    [event] = live_board.events_between(category["tournament_id"], before, after)
    assert event.name == "area" and json.loads(event.data)["id"] == areas[0].id


def test_caso_8_crear_o_borrar_un_area_o_cambiar_el_estado_manda_el_snapshot_completo(
    db_session, _test_db, category, areas
):
    tournament_id = category["tournament_id"]
    before = _snapshot(_test_db, tournament_id)
    new_area = Area(tournament_id=tournament_id, name="Área 3", color="#FB8C00")
    db_session.add(new_area)
    db_session.commit()
    created = _snapshot(_test_db, tournament_id)
    db_session.delete(new_area)
    db_session.commit()
    deleted = _snapshot(_test_db, tournament_id)
    db_session.get(Tournament, tournament_id).stored_status = TournamentStatus.FINISHED
    db_session.commit()
    finished = _snapshot(_test_db, tournament_id)

    for previous, current in ((before, created), (created, deleted), (deleted, finished)):
        [event] = live_board.events_between(tournament_id, previous, current)
        assert event.name == "snapshot" and json.loads(event.data) == current.board.model_dump(mode="json")


def test_caso_8_el_primer_evento_de_quien_conecta_es_el_snapshot(_test_db, category):
    current = _snapshot(_test_db, category["tournament_id"])

    [event] = live_board.events_between(category["tournament_id"], None, current)

    assert event.name == "snapshot"


def test_caso_8_el_stream_manda_el_snapshot_y_luego_el_area_que_cambio(
    client, db_session, anon_client, semifinals, areas, category, score_rounds, monkeypatch
):
    first, _, _ = semifinals
    place_in_queue(db_session, areas[0].id, first["id"])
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


# Casos 9 y 10: caché de eventos por par de versiones


def _commit_and_snapshot(db_session, _test_db, tournament_id, name):
    db_session.add(Area(tournament_id=tournament_id, name=name, color="#FB8C00"))
    db_session.commit()
    return _snapshot(_test_db, tournament_id)


def test_caso_9_los_eventos_se_calculan_una_vez_por_par_de_versiones_y_se_comparten(
    db_session, _test_db, category, monkeypatch
):
    tournament_id = category["tournament_id"]
    before = _snapshot(_test_db, tournament_id)
    after = _commit_and_snapshot(db_session, _test_db, tournament_id, "Área 3")
    calls = []
    real = live_board.board_events
    monkeypatch.setattr(live_board, "board_events", lambda *args: calls.append(args) or real(*args))

    first_client = live_board.events_between(tournament_id, before, after)
    second_client = live_board.events_between(tournament_id, before, after)

    assert len(calls) == 1
    assert first_client is second_client


def test_caso_10_un_cliente_que_quedo_atras_de_la_cache_recibe_el_snapshot(db_session, _test_db, category, monkeypatch):
    monkeypatch.setattr(live_board, "HISTORY_SIZE", 2)
    tournament_id = category["tournament_id"]
    oldest = _snapshot(_test_db, tournament_id)
    _commit_and_snapshot(db_session, _test_db, tournament_id, "Área 3")
    _commit_and_snapshot(db_session, _test_db, tournament_id, "Área 4")
    newest = _commit_and_snapshot(db_session, _test_db, tournament_id, "Área 5")

    [event] = live_board.events_between(tournament_id, oldest, newest)

    assert event.name == "snapshot" and json.loads(event.data) == newest.board.model_dump(mode="json")


# Caso 12: privacidad


def test_caso_12_ni_la_foto_ni_el_stream_traen_datos_personales(
    client, anon_client, db_session, semifinals, areas, category, score_rounds, monkeypatch
):
    first, second, _ = semifinals
    place_in_queue(db_session, areas[0].id, first["id"], second["id"])
    score_rounds(client, first["id"], (5, 1))
    monkeypatch.setattr(live, "STREAM_MAX_SECONDS", 0)  # el stream manda la foto y se cierra
    url = _live_url(category["tournament_id"])

    photo = anon_client.get(url).json()
    streamed = [data for _, data in _parse_sse(anon_client.get(f"{url}/stream").text)]

    assert streamed and not SENSITIVE_FIELDS & (set(keys_of(photo)) | set(keys_of(streamed)))


def test_un_id_inexistente_no_consulta_la_base_otra_vez_en_la_misma_version(anon_client, monkeypatch):
    calls = []
    real = live_board.build_board
    monkeypatch.setattr(live_board, "build_board", lambda *args: calls.append(args) or real(*args))

    first = anon_client.get(_live_url(99999))
    second = anon_client.get(_live_url(99999))

    assert (first.status_code, second.status_code, len(calls)) == (404, 404, 1)
