"""Fases del combate e inspección, y hora real de fin (tablas «Fases del combate e inspección» y «Hora estimada», caso
11 y 12, de la 0.11.0 en docs/BACKLOG.md)."""

import pytest

from app.models import Match, MatchStatus, TournamentStatus


@pytest.fixture()
def started(started_bracket):
    """`started(n)`: inscribe `n` atletas, inicia el torneo y devuelve las rondas de la llave."""
    return started_bracket


def _url(match, suffix):
    return f"/api/v1/matches/{match['id']}/{suffix}"


def _call(client, match):
    return client.post(_url(match, "call"))


def _undo_call(client, match):
    return client.delete(_url(match, "call"))


def _inspect(client, match, **marks):
    return client.put(_url(match, "inspection"), json=marks)


def _get(client, match):
    return client.get(f"/api/v1/matches/{match['id']}").json()


def _phase_of(client, match):
    read = _get(client, match)
    return read["phase"], read["red_inspected"], read["blue_inspected"]


def test_casos_1_2_3_5_6_y_7_se_llama_un_combate_con_los_dos_atletas_y_la_inspeccion_lo_deja_listo(client, started):
    [[first, second], [final]] = started(4)

    assert _phase_of(client, first) == ("pending", False, False)  # caso 1
    assert _get(client, first)["status"] == "pending"
    assert _call(client, final).status_code == 409  # caso 3: un lado por definir
    assert _get(client, final)["phase"] == "pending"

    resp = _call(client, first)  # caso 2
    _call(client, second)
    assert resp.status_code == 200
    assert resp.json()["phase"] == "called"
    assert _phase_of(client, second)[0] == "called"

    marked = _inspect(client, first, red_inspected=True)  # caso 5
    assert marked.status_code == 200
    assert (marked.json()["phase"], marked.json()["red_inspected"], marked.json()["blue_inspected"]) == ("called", True, False)
    both = _inspect(client, first, blue_inspected=True)  # caso 6: el segundo lado lo deja listo
    assert (both.json()["phase"], both.json()["red_inspected"], both.json()["blue_inspected"]) == ("ready", True, True)
    unmarked = _inspect(client, first, red_inspected=False)  # caso 7: desmarcar vuelve a llamado
    assert (unmarked.json()["phase"], unmarked.json()["red_inspected"], unmarked.json()["blue_inspected"]) == ("called", False, True)
    assert _inspect(client, second, red_inspected=True, blue_inspected=True).json()["phase"] == "ready"  # en un pedido


def test_casos_9_10_y_11_deshacer_el_llamado_y_el_primer_round_con_su_hora_real_de_fin(client, clock, started, score_rounds):
    [[first, second], _] = started(4)
    _call(client, first)
    _call(client, second)
    _inspect(client, second, red_inspected=True, blue_inspected=True)

    for match in (first, second):  # caso 9: llamado o listo, sin rounds
        resp = _undo_call(client, match)
        assert resp.status_code == 200
        assert (resp.json()["phase"], resp.json()["red_inspected"], resp.json()["blue_inspected"]) == (
            "pending",
            False,
            False,
        )
    assert _undo_call(client, second).status_code == 409  # sin llamado

    _call(client, first)
    score_rounds(client, first["id"], (10, 5))  # caso 10: el primer round no cambia la fase

    read = _get(client, first)
    assert (read["status"], read["phase"], len(read["round_scores"]), read["finished_at"]) == ("pending", "called", 1, None)
    assert _undo_call(client, first).status_code == 409  # con rounds
    assert _get(client, first)["phase"] == "called"
    [uncalled] = score_rounds(client, second["id"], (10, 5))  # caso 11: sin llamar también se acepta
    assert uncalled.status_code == 201

    # «Hora estimada», caso 11: el round que termina el combate fija la hora real de fin.
    clock.advance(minutes=7)
    last = client.post(_url(first, "rounds"), json={"round_number": 2, "red_points": 10, "blue_points": 5})
    assert last.status_code == 201
    assert _get(client, first)["finished_at"].startswith("2025-11-01T12:07:00")


def test_casos_4_y_8_no_se_llama_ni_se_inspecciona_fuera_de_su_fase(client, started, score_rounds):
    [quarterfinals, *_] = started(8)
    called, ready, in_progress, finished = quarterfinals

    assert _inspect(client, called, red_inspected=True).status_code == 409  # caso 8: pendiente
    assert _phase_of(client, called) == ("pending", False, False)
    _call(client, called)
    _call(client, ready)
    _inspect(client, ready, red_inspected=True, blue_inspected=True)
    score_rounds(client, in_progress["id"], (10, 5))
    score_rounds(client, finished["id"], (10, 5), (10, 5))

    for match in (called, ready, in_progress, finished):  # caso 4
        assert _call(client, match).status_code == 409, match["id"]
    assert _phase_of(client, ready)[0] == "ready"

    score_rounds(client, called["id"], (10, 5))  # caso 8: llamado pero ya con rounds, o terminado
    for match in (called, finished):
        assert _inspect(client, match, red_inspected=True).status_code == 409, match["id"]
    assert _phase_of(client, called)[1] is False


def test_casos_12_y_13_el_retiro_de_un_llamado_es_walkover_fija_la_hora_y_deshacerlo_devuelve_fase_y_hora(
    client, clock, started
):
    [[first, second], [final]] = started(4)
    _call(client, first)
    clock.advance(minutes=3)

    resp = client.post(_url(first, "forfeit"), json={"athlete_id": first["athlete_red_id"]})

    assert resp.status_code == 200
    assert (resp.json()["status"], resp.json()["winner_id"]) == ("walkover", first["athlete_blue_id"])
    assert _get(client, first)["phase"] is None
    assert _get(client, first)["finished_at"].startswith("2025-11-01T12:03:00")  # «Hora estimada», caso 11

    client.post(_url(second, "forfeit"), json={"athlete_id": second["athlete_red_id"]})
    _call(client, final)
    _inspect(client, final, red_inspected=True, blue_inspected=True)
    assert _phase_of(client, final)[0] == "ready"

    # La final tiene rounds vacíos: el retiro se puede deshacer y la final pierde un lado.
    assert client.delete(_url(first, "forfeit")).status_code == 200

    assert _get(client, first)["phase"] == "called"
    assert _get(client, first)["finished_at"] is None  # «Hora estimada», caso 12
    assert _phase_of(client, final) == ("pending", False, False)


def test_caso_13_un_terminado_no_tiene_fase_y_las_fases_solo_van_con_el_torneo_en_curso(client, db_session, started):
    [[first, second], _] = started(4)
    _call(client, first)
    row = db_session.get(Match, first["id"])
    row.bracket.tournament.stored_status = TournamentStatus.FINISHED
    db_session.commit()

    assert _call(client, second).status_code == 409
    assert _inspect(client, first, red_inspected=True).status_code == 409
    assert _undo_call(client, first).status_code == 409

    for final_status in (MatchStatus.FINISHED, MatchStatus.WALKOVER, MatchStatus.BYE, MatchStatus.NO_CONTEST):
        row.status = final_status
        db_session.commit()
        assert _get(client, first)["phase"] is None, final_status


def test_las_fases_piden_token_y_combate_existente_y_los_walkover_y_pases_automaticos_no_tienen_hora_de_fin(
    client, anon_client, started
):
    rounds = started(3)
    [match] = [m for m in rounds[0] if m["status"] == "pending"]

    assert anon_client.post(_url(match, "call")).status_code == 401
    assert anon_client.delete(_url(match, "call")).status_code == 401
    assert anon_client.put(_url(match, "inspection"), json={}).status_code == 401
    assert client.post("/api/v1/matches/999999/call").status_code == 404
    assert client.delete("/api/v1/matches/999999/call").status_code == 404
    assert client.put("/api/v1/matches/999999/inspection", json={}).status_code == 404
    # «Hora estimada», caso 11
    assert all(match["finished_at"] is None for round_matches in rounds for match in round_matches)
    for round_matches in rounds:
        for match in round_matches:
            assert _get(client, match)["finished_at"] is None
