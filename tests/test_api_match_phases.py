import pytest

from app.models import Match, MatchStatus, TournamentStatus


@pytest.fixture()
def started(started_bracket):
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


def test_fases_casos_1_2_3_5_6_y_7_se_llama_un_combate_con_los_dos_atletas_y_la_inspeccion_lo_deja_listo(client, started):
    [[first, second], [final]] = started(4)

    assert _phase_of(client, first) == ("pending", False, False)
    assert _get(client, first)["status"] == "pending"
    assert None in (final["athlete_red_id"], final["athlete_blue_id"])
    assert _call(client, final).status_code == 409
    assert _get(client, final)["phase"] == "pending"

    resp = _call(client, first)
    _call(client, second)
    assert resp.status_code == 200
    assert resp.json()["phase"] == "called"
    assert _phase_of(client, second)[0] == "called"

    marked = _inspect(client, first, red_inspected=True)
    assert marked.status_code == 200
    assert (marked.json()["phase"], marked.json()["red_inspected"], marked.json()["blue_inspected"]) == ("called", True, False)
    second_side_makes_it_ready = _inspect(client, first, blue_inspected=True).json()
    assert (
        second_side_makes_it_ready["phase"],
        second_side_makes_it_ready["red_inspected"],
        second_side_makes_it_ready["blue_inspected"],
    ) == ("ready", True, True)
    unmarking_goes_back_to_called = _inspect(client, first, red_inspected=False).json()
    assert (
        unmarking_goes_back_to_called["phase"],
        unmarking_goes_back_to_called["red_inspected"],
        unmarking_goes_back_to_called["blue_inspected"],
    ) == ("called", False, True)
    both_sides_in_one_request = _inspect(client, second, red_inspected=True, blue_inspected=True)
    assert both_sides_in_one_request.json()["phase"] == "ready"


def test_fases_casos_9_10_y_11_y_hora_estimada_caso_11_deshacer_el_llamado_y_el_primer_round_con_su_hora_real_de_fin(client, clock, started, score_rounds):
    [[first, second], _] = started(4)
    _call(client, first)
    _call(client, second)
    _inspect(client, second, red_inspected=True, blue_inspected=True)

    for called_or_ready_without_rounds in (first, second):
        resp = _undo_call(client, called_or_ready_without_rounds)
        assert resp.status_code == 200
        assert (resp.json()["phase"], resp.json()["red_inspected"], resp.json()["blue_inspected"]) == (
            "pending",
            False,
            False,
        )
    not_called = _undo_call(client, second)
    assert not_called.status_code == 409

    _call(client, first)
    score_rounds(client, first["id"], (10, 5))

    read = _get(client, first)
    assert (read["status"], read["phase"], len(read["round_scores"]), read["finished_at"]) == ("pending", "called", 1, None)
    with_rounds = _undo_call(client, first)
    assert with_rounds.status_code == 409
    assert _get(client, first)["phase"] == "called"
    [uncalled] = score_rounds(client, second["id"], (10, 5))
    assert uncalled.status_code == 201

    clock.advance(minutes=7)
    last = client.post(_url(first, "rounds"), json={"round_number": 2, "red_points": 10, "blue_points": 5})
    assert last.status_code == 201
    assert _get(client, first)["finished_at"].startswith("2025-11-01T12:07:00")


def test_fases_casos_4_y_8_no_se_llama_ni_se_inspecciona_fuera_de_su_fase(client, started, score_rounds):
    [quarterfinals, *_] = started(8)
    called, ready, in_progress, finished = quarterfinals

    inspect_while_pending = _inspect(client, called, red_inspected=True)
    assert inspect_while_pending.status_code == 409
    assert _phase_of(client, called) == ("pending", False, False)
    _call(client, called)
    _call(client, ready)
    _inspect(client, ready, red_inspected=True, blue_inspected=True)
    score_rounds(client, in_progress["id"], (10, 5))
    score_rounds(client, finished["id"], (10, 5), (10, 5))

    for match in (called, ready, in_progress, finished):
        assert _call(client, match).status_code == 409, match["id"]
    assert _phase_of(client, ready)[0] == "ready"

    score_rounds(client, called["id"], (10, 5))
    for called_with_rounds_or_finished in (called, finished):
        resp = _inspect(client, called_with_rounds_or_finished, red_inspected=True)
        assert resp.status_code == 409, called_with_rounds_or_finished["id"]
    assert _phase_of(client, called)[1] is False


def test_fases_casos_12_y_13_y_hora_estimada_casos_11_y_12_el_retiro_de_un_llamado_es_walkover_fija_la_hora_y_deshacerlo_devuelve_fase_y_hora(
    client, clock, started
):
    [[first, second], [final]] = started(4)
    _call(client, first)
    clock.advance(minutes=3)

    resp = client.post(_url(first, "forfeit"), json={"athlete_id": first["athlete_red_id"]})

    assert resp.status_code == 200
    assert (resp.json()["status"], resp.json()["winner_id"]) == ("walkover", first["athlete_blue_id"])
    assert _get(client, first)["phase"] is None
    assert _get(client, first)["finished_at"].startswith("2025-11-01T12:03:00")

    client.post(_url(second, "forfeit"), json={"athlete_id": second["athlete_red_id"]})
    _call(client, final)
    _inspect(client, final, red_inspected=True, blue_inspected=True)
    assert _phase_of(client, final)[0] == "ready"

    assert _get(client, final)["round_scores"] == []
    undo_while_the_final_has_no_rounds = client.delete(_url(first, "forfeit"))
    assert undo_while_the_final_has_no_rounds.status_code == 200

    assert _get(client, first)["phase"] == "called"
    assert _get(client, first)["finished_at"] is None
    assert _phase_of(client, final) == ("pending", False, False)


def test_fases_caso_13_un_terminado_no_tiene_fase_y_las_fases_solo_van_con_el_torneo_en_curso(client, db_session, started):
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


def test_hora_estimada_caso_11_las_fases_piden_token_y_combate_existente_y_los_walkover_y_pases_automaticos_no_tienen_hora_de_fin(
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
    assert all(match["finished_at"] is None for round_matches in rounds for match in round_matches)
    for round_matches in rounds:
        for match in round_matches:
            assert _get(client, match)["finished_at"] is None
