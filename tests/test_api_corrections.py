"""Corregir un combate ya cargado, con bitácora (tabla «Corregir un combate» de la 0.12.0 en docs/BACKLOG.md)."""

import pytest

from app.models import Match, MatchStatus, Tournament, TournamentStatus
from app.services.brackets import generate_exhibition_bracket


def _correct(client, match, rounds, winner_id=None, win_method=None):
    body = {"round_scores": [{"red_points": red, "blue_points": blue} for red, blue in rounds]}
    if winner_id is not None:
        body["winner_id"] = winner_id
    if win_method is not None:
        body["win_method"] = win_method
    return client.post(f"/api/v1/matches/{match['id']}/corrections", json=body)


def _get(client, match):
    return client.get(f"/api/v1/matches/{match['id']}").json()


def _log(client, match):
    return client.get(f"/api/v1/matches/{match['id']}/corrections")


@pytest.fixture()
def finished_semifinal(client, started_bracket, score_rounds):
    """Llave de 4 con la primera semifinal ganada por el rojo (2-0 por puntos)."""
    [semifinals, [final]] = started_bracket(4)
    score_rounds(client, semifinals[0]["id"], (10, 5), (10, 5))
    return semifinals, final


def test_caso_1_correct_rounds_without_changing_the_winner_logs_the_previous_result(client, clock, finished_semifinal):
    [semifinals, _] = finished_semifinal
    match = semifinals[0]
    clock.advance(minutes=10)

    resp = _correct(client, match, [(8, 5), (9, 4)])

    assert resp.status_code == 200
    assert resp.json()["winner_id"] == match["athlete_red_id"]
    assert [(r["round_number"], r["red_points"], r["blue_points"]) for r in resp.json()["round_scores"]] == [(1, 8, 5), (2, 9, 4)]
    [entry] = _log(client, match).json()
    assert entry["corrected_by"] == "admin"
    assert entry["previous"] == {
        "status": "finished",
        "winner_id": match["athlete_red_id"],
        "win_method": "points",
        "forfeited_athlete_id": None,
        "round_scores": [
            {"round_number": 1, "red_points": 10, "blue_points": 5},
            {"round_number": 2, "red_points": 10, "blue_points": 5},
        ],
    }


@pytest.mark.parametrize("win_method", [None, "points"])
def test_caso_2_points_derive_the_winner_from_the_rounds(client, finished_semifinal, win_method):
    [semifinals, _] = finished_semifinal
    match = semifinals[0]

    assert _correct(client, match, [(5, 10), (5, 10)], win_method=win_method).json()["winner_id"] == match["athlete_blue_id"]
    assert _correct(client, match, [(5, 5), (5, 10)], win_method=win_method).status_code == 422  # empate
    assert _correct(client, match, [(10, 5), (10, 5), (5, 10)], win_method=win_method).status_code == 422  # ya había ganado
    assert _correct(client, match, [(10, 5)], win_method=win_method).status_code == 422  # nadie llega a rounds_to_win
    assert _correct(client, match, [], win_method=win_method).status_code == 422
    assert _correct(client, match, [(10, 5), (10, 5)], winner_id=match["athlete_blue_id"], win_method=win_method).status_code == 422
    assert _correct(client, match, [(10, 5), (10, 5)], winner_id=match["athlete_red_id"], win_method=win_method).status_code == 200


@pytest.mark.parametrize("win_method", ["withdrawal", "disqualification"])
def test_caso_3_withdrawal_and_disqualification_need_a_winner_and_allow_fewer_rounds(client, finished_semifinal, win_method):
    [semifinals, _] = finished_semifinal
    match = semifinals[0]
    blue = match["athlete_blue_id"]

    assert _correct(client, match, [(5, 10)], win_method=win_method).status_code == 422  # sin winner_id
    assert _correct(client, match, [(5, 10)], winner_id=blue + 999, win_method=win_method).status_code == 422
    assert _correct(client, match, [(5, 5)], winner_id=blue, win_method=win_method).status_code == 422  # empate

    with_rounds = _correct(client, match, [(5, 10)], winner_id=blue, win_method=win_method)
    assert with_rounds.status_code == 200
    assert (with_rounds.json()["status"], with_rounds.json()["win_method"]) == ("finished", win_method)
    assert with_rounds.json()["forfeited_athlete_id"] == match["athlete_red_id"]

    without_rounds = _correct(client, match, [], winner_id=blue, win_method=win_method)
    assert without_rounds.status_code == 200
    assert (without_rounds.json()["status"], without_rounds.json()["round_scores"]) == ("walkover", [])


def test_caso_4_a_forfeit_can_be_corrected_but_automatic_results_and_pending_matches_cannot(client, db_session, started_bracket):
    [semifinals, [final]] = started_bracket(4)
    red, blue = semifinals[0]["athlete_red_id"], semifinals[0]["athlete_blue_id"]
    client.post(f"/api/v1/matches/{semifinals[0]['id']}/forfeit", json={"athlete_id": red})

    resp = _correct(client, semifinals[0], [(10, 5), (5, 10), (5, 10)], winner_id=None)  # gana el azar de los rounds: azul
    assert resp.status_code == 200
    assert (resp.json()["status"], resp.json()["winner_id"]) == ("finished", blue)

    assert _correct(client, semifinals[1], [(10, 5), (10, 5)]).status_code == 409  # pending
    row = db_session.get(Match, semifinals[1]["id"])
    row.status, row.finished_at = MatchStatus.WALKOVER, None  # walkover automático: sin forfeited_athlete_id
    db_session.commit()
    assert _correct(client, semifinals[1], [], winner_id=semifinals[1]["athlete_red_id"], win_method="withdrawal").status_code == 409


def test_caso_4_no_contest_is_409(client, db_session, started_bracket):
    [semifinals, _] = started_bracket(4)
    row = db_session.get(Match, semifinals[0]["id"])
    row.status, row.athlete_red_id, row.athlete_blue_id = MatchStatus.NO_CONTEST, None, None
    db_session.commit()

    assert _correct(client, semifinals[0], [], winner_id=1, win_method="withdrawal").status_code == 409


def test_caso_4_bye_is_409(client, started_bracket):
    [first_round, _] = started_bracket(3)
    bye = next(m for m in first_round if m["status"] == "bye")

    assert _correct(client, bye, [], winner_id=bye["winner_id"], win_method="withdrawal").status_code == 409


def test_caso_5_after_the_window_or_without_finished_at_is_409(client, clock, db_session, finished_semifinal):
    [semifinals, _] = finished_semifinal
    match = semifinals[0]
    clock.advance(minutes=30)
    assert _correct(client, match, [(8, 5), (9, 4)]).status_code == 200  # justo en el plazo

    clock.advance(minutes=1)
    resp = _correct(client, match, [(8, 5), (9, 4)])
    assert resp.status_code == 409
    assert resp.json()["detail"] == "Pasó el plazo para corregir este combate"

    db_session.get(Match, match["id"]).finished_at = None  # resultado de antes de la 0.11.0
    db_session.commit()
    assert _correct(client, match, [(8, 5), (9, 4)]).status_code == 409


def test_caso_6_a_finished_tournament_closes_the_corrections(client, db_session, finished_semifinal):
    [semifinals, _] = finished_semifinal
    db_session.query(Tournament).update({"stored_status": TournamentStatus.FINISHED})
    db_session.commit()

    assert _correct(client, semifinals[0], [(8, 5), (9, 4)]).status_code == 409


def test_caso_7_a_new_winner_takes_the_place_in_the_next_match_and_resets_its_inspection(client, finished_semifinal):
    [semifinals, final] = finished_semifinal
    match = semifinals[0]
    assert _get(client, final)["athlete_red_id"] == match["athlete_red_id"]

    resp = _correct(client, match, [(5, 10), (5, 10)])

    assert resp.status_code == 200
    assert _get(client, final)["athlete_red_id"] == match["athlete_blue_id"]  # slot par: lado rojo


def test_caso_7_inspection_of_the_replaced_side_goes_back_to_false(client, score_rounds, started_bracket):
    [semifinals, [final]] = started_bracket(4)
    score_rounds(client, semifinals[0]["id"], (10, 5), (10, 5))
    score_rounds(client, semifinals[1]["id"], (10, 5), (10, 5))
    client.post(f"/api/v1/matches/{final['id']}/call")
    client.put(f"/api/v1/matches/{final['id']}/inspection", json={"red_inspected": True, "blue_inspected": True})
    assert _get(client, final)["phase"] == "ready"

    assert _correct(client, semifinals[0], [(5, 10), (5, 10)]).status_code == 200

    after = _get(client, final)
    assert (after["red_inspected"], after["blue_inspected"]) == (False, True)
    assert after["athlete_red_id"] == semifinals[0]["athlete_blue_id"]
    assert after["phase"] == "called"


def test_caso_7_the_blue_side_too(client, score_rounds, started_bracket):
    [semifinals, [final]] = started_bracket(4)
    score_rounds(client, semifinals[0]["id"], (10, 5), (10, 5))
    score_rounds(client, semifinals[1]["id"], (10, 5), (10, 5))
    client.post(f"/api/v1/matches/{final['id']}/call")
    client.put(f"/api/v1/matches/{final['id']}/inspection", json={"red_inspected": True, "blue_inspected": True})

    assert _correct(client, semifinals[1], [(5, 10), (5, 10)]).status_code == 200

    after = _get(client, final)
    assert (after["red_inspected"], after["blue_inspected"], after["phase"]) == (True, False, "called")
    assert after["athlete_blue_id"] == semifinals[1]["athlete_blue_id"]


def test_undo_forfeit_after_a_correction_that_wins_by_points_is_409(client, finished_semifinal):
    [semifinals, _] = finished_semifinal
    match = semifinals[0]
    assert _correct(client, match, [(10, 5), (10, 5)], winner_id=match["athlete_red_id"], win_method="withdrawal").status_code == 200

    resp = client.delete(f"/api/v1/matches/{match['id']}/forfeit")

    assert resp.status_code == 409
    assert _get(client, match)["status"] == "finished"


def test_caso_8_if_the_next_match_was_fought_changing_the_winner_is_409_and_nothing_changes(client, score_rounds, started_bracket):
    [semifinals, [final]] = started_bracket(4)
    score_rounds(client, semifinals[0]["id"], (10, 5), (10, 5))
    score_rounds(client, semifinals[1]["id"], (10, 5), (10, 5))
    score_rounds(client, final["id"], (10, 5))  # la final ya tiene rounds

    assert _correct(client, semifinals[0], [(5, 10), (5, 10)]).status_code == 409
    assert _get(client, semifinals[0])["winner_id"] == semifinals[0]["athlete_red_id"]
    assert _log(client, semifinals[0]).json() == []
    # Sin cambiar el ganador sí se puede corregir.
    assert _correct(client, semifinals[0], [(8, 5), (9, 4)]).status_code == 200


def test_caso_8_a_next_match_resolved_by_walkover_also_blocks(client, db_session, started_bracket, score_rounds):
    [semifinals, [final]] = started_bracket(4)
    row = db_session.get(Match, semifinals[1]["id"])
    row.status, row.athlete_red_id, row.athlete_blue_id = MatchStatus.NO_CONTEST, None, None
    db_session.commit()
    score_rounds(client, semifinals[0]["id"], (10, 5), (10, 5))
    assert _get(client, final)["status"] == "walkover"

    assert _correct(client, semifinals[0], [(5, 10), (5, 10)]).status_code == 409


def test_caso_9_changing_the_winner_of_the_final_recalculates_the_podium(client, score_rounds, started_bracket, category):
    [semifinals, [final]] = started_bracket(4)
    for semifinal in semifinals:
        score_rounds(client, semifinal["id"], (10, 5), (10, 5))
    final = _get(client, final)
    score_rounds(client, final["id"], (10, 5), (10, 5))

    def podium():
        podiums = client.get(f"/api/v1/tournaments/{category['tournament_id']}/podiums").json()
        return next(p for p in podiums if p["category_id"] == category["id"])

    assert podium()["gold"]["id"] == final["athlete_red_id"]

    assert _correct(client, final, [(5, 10), (5, 10)]).status_code == 200

    assert podium()["gold"]["id"] == final["athlete_blue_id"]
    assert podium()["silver"]["id"] == final["athlete_red_id"]


def test_caso_10_finished_at_does_not_move_with_a_correction(client, clock, finished_semifinal):
    [semifinals, _] = finished_semifinal
    before = _get(client, semifinals[0])["finished_at"]
    clock.advance(minutes=20)

    _correct(client, semifinals[0], [(8, 5), (9, 4)])

    assert _get(client, semifinals[0])["finished_at"] == before


def test_caso_11_two_corrections_log_two_rows_each_with_the_value_just_before(client, finished_semifinal):
    [semifinals, _] = finished_semifinal
    _correct(client, semifinals[0], [(8, 5), (9, 4)])
    _correct(client, semifinals[0], [(5, 10), (5, 10)])

    first, second = _log(client, semifinals[0]).json()

    assert [r["red_points"] for r in first["previous"]["round_scores"]] == [10, 10]
    assert [r["red_points"] for r in second["previous"]["round_scores"]] == [8, 9]
    assert second["previous"]["winner_id"] == semifinals[0]["athlete_red_id"]


def test_caso_12_the_log_is_oldest_first_and_a_missing_match_is_404(client, clock, finished_semifinal):
    [semifinals, _] = finished_semifinal
    _correct(client, semifinals[0], [(8, 5), (9, 4)])
    clock.advance(minutes=1)
    _correct(client, semifinals[0], [(7, 5), (9, 4)])

    resp = _log(client, semifinals[0])

    assert resp.status_code == 200
    times = [entry["corrected_at"] for entry in resp.json()]
    assert times == sorted(times) and len(times) == 2
    assert client.get("/api/v1/matches/9999/corrections").status_code == 404
    assert client.post("/api/v1/matches/9999/corrections", json={"round_scores": []}).status_code == 404


def test_caso_13_without_a_token_it_is_401(anon_client, finished_semifinal):
    """Sin token, 401. Un usuario del equipo sin rol `admin` recibe 403 (lo cubren los tests de roles); los permisos por
    rol de los demás endpoints llegan en otro carril."""
    [semifinals, _] = finished_semifinal
    url = f"/api/v1/matches/{semifinals[0]['id']}/corrections"

    assert anon_client.post(url, json={"round_scores": []}).status_code == 401
    assert anon_client.get(url).status_code == 401


def test_caso_14_correction_window_minutes_is_30_and_only_editable_in_draft(client, draft_tournament, set_tournament_status):
    url = f"/api/v1/tournaments/{draft_tournament['id']}"
    assert draft_tournament["correction_window_minutes"] == 30

    assert client.patch(url, json={"correction_window_minutes": 45}).json()["correction_window_minutes"] == 45
    assert client.patch(url, json={"correction_window_minutes": 0}).status_code == 422
    assert client.patch(url, json={"correction_window_minutes": 241}).status_code == 422
    assert client.patch(url, json={"correction_window_minutes": None}).status_code == 422
    assert client.patch(url, json={"correction_window_minutes": 240}).status_code == 200

    set_tournament_status(client, draft_tournament["id"], "registration_open")
    assert client.patch(url, json={"correction_window_minutes": 60}).status_code == 409


def test_caso_14_a_longer_window_lets_correct_later(client, clock, finished_semifinal, db_session):
    [semifinals, _] = finished_semifinal
    db_session.query(Tournament).update({"correction_window_minutes": 60})
    db_session.commit()
    clock.advance(minutes=45)

    assert _correct(client, semifinals[0], [(8, 5), (9, 4)]).status_code == 200


def test_caso_15_an_exhibition_bracket_is_corrected_like_a_category(client, db_session, tournament, started_bracket, score_rounds):
    started_bracket(4)
    from app.models import Registration

    athlete_ids = [r.athlete_id for r in db_session.query(Registration)]
    bracket = generate_exhibition_bracket(db_session, db_session.get(Tournament, tournament["id"]), athlete_ids, None)
    db_session.commit()
    first = next(m for m in bracket.matches if m.round_number == 1)
    match = {"id": first.id}
    score_rounds(client, first.id, (10, 5), (10, 5))

    resp = _correct(client, match, [(5, 10), (5, 10)])

    assert resp.status_code == 200
    assert resp.json()["winner_id"] == first.athlete_blue_id


def test_caso_16_forfeit_kinds_with_rounds_that_already_give_rounds_to_win_to_a_side(client, finished_semifinal):
    [semifinals, _] = finished_semifinal
    match = semifinals[0]
    red, blue = match["athlete_red_id"], match["athlete_blue_id"]

    assert _correct(client, match, [(10, 5), (10, 5)], winner_id=blue, win_method="withdrawal").status_code == 422
    assert _correct(client, match, [(10, 5), (10, 5)], winner_id=blue, win_method="disqualification").status_code == 422
    resp = _correct(client, match, [(10, 5), (10, 5)], winner_id=red, win_method="withdrawal")
    assert resp.status_code == 200  # ya estaba ganado por puntos
    assert resp.json()["win_method"] == "withdrawal"
