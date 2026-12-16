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
    [semifinals, [final]] = started_bracket(4)
    score_rounds(client, semifinals[0]["id"], (10, 5), (10, 5))
    return semifinals, final


def test_casos_1_7_10_a_13_a_correction_logs_the_previous_result_and_a_new_winner_takes_the_next_match(
    client, anon_client, clock, finished_semifinal
):
    [semifinals, final] = finished_semifinal
    match = semifinals[0]
    finished_at = _get(client, match)["finished_at"]
    assert _get(client, final)["athlete_red_id"] == match["athlete_red_id"]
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
    assert _get(client, match)["finished_at"] == finished_at

    even_slot_feeds_the_red_side = match["slot"] % 2 == 0
    assert even_slot_feeds_the_red_side
    clock.advance(minutes=1)
    assert _correct(client, match, [(5, 10), (5, 10)]).status_code == 200
    assert _get(client, final)["athlete_red_id"] == match["athlete_blue_id"]

    log = _log(client, match)
    assert log.status_code == 200
    first, second = log.json()
    assert [r["red_points"] for r in first["previous"]["round_scores"]] == [10, 10]
    assert [r["red_points"] for r in second["previous"]["round_scores"]] == [8, 9]
    assert second["previous"]["winner_id"] == match["athlete_red_id"]
    assert first["corrected_at"] < second["corrected_at"]
    assert client.get("/api/v1/matches/9999/corrections").status_code == 404
    assert client.post("/api/v1/matches/9999/corrections", json={"round_scores": []}).status_code == 404
    url = f"/api/v1/matches/{match['id']}/corrections"
    assert anon_client.post(url, json={"round_scores": []}).status_code == 401
    assert anon_client.get(url).status_code == 401


def test_casos_2_16_points_derive_the_winner_and_a_forfeit_kind_cannot_go_against_the_rounds(client, finished_semifinal):
    [semifinals, _] = finished_semifinal
    match = semifinals[0]
    red, blue = match["athlete_red_id"], match["athlete_blue_id"]

    with_a_tied_round = [(5, 5), (5, 10)]
    a_round_after_red_already_won = [(10, 5), (10, 5), (5, 10)]
    nobody_reaches_rounds_to_win = [(10, 5)]
    for default_or_explicit_points in (None, "points"):
        win_method = default_or_explicit_points
        assert _correct(client, match, [(5, 10), (5, 10)], win_method=win_method).json()["winner_id"] == blue, win_method
        assert _correct(client, match, with_a_tied_round, win_method=win_method).status_code == 422
        assert _correct(client, match, a_round_after_red_already_won, win_method=win_method).status_code == 422
        assert _correct(client, match, nobody_reaches_rounds_to_win, win_method=win_method).status_code == 422
        assert _correct(client, match, [], win_method=win_method).status_code == 422
        assert _correct(client, match, [(10, 5), (10, 5)], winner_id=blue, win_method=win_method).status_code == 422
        assert _correct(client, match, [(10, 5), (10, 5)], winner_id=red, win_method=win_method).status_code == 200

    assert _correct(client, match, [(10, 5), (10, 5)], winner_id=blue, win_method="withdrawal").status_code == 422
    assert _correct(client, match, [(10, 5), (10, 5)], winner_id=blue, win_method="disqualification").status_code == 422
    already_won_on_points = _correct(client, match, [(10, 5), (10, 5)], winner_id=red, win_method="withdrawal")
    assert (already_won_on_points.status_code, already_won_on_points.json()["win_method"]) == (200, "withdrawal")
    undo_a_withdrawal_already_won_on_points = client.delete(f"/api/v1/matches/{match['id']}/forfeit")
    assert undo_a_withdrawal_already_won_on_points.status_code == 409
    assert _get(client, match)["status"] == "finished"


def test_caso_3_withdrawal_and_disqualification_need_a_winner_and_allow_fewer_rounds(client, finished_semifinal):
    [semifinals, _] = finished_semifinal
    match = semifinals[0]
    blue = match["athlete_blue_id"]

    for win_method in ("withdrawal", "disqualification"):
        assert _correct(client, match, [(5, 10)], win_method=win_method).status_code == 422
        assert _correct(client, match, [(5, 10)], winner_id=blue + 999, win_method=win_method).status_code == 422
        tied_round = [(5, 5)]
        assert _correct(client, match, tied_round, winner_id=blue, win_method=win_method).status_code == 422

        with_rounds = _correct(client, match, [(5, 10)], winner_id=blue, win_method=win_method)
        assert with_rounds.status_code == 200
        assert (with_rounds.json()["status"], with_rounds.json()["win_method"]) == ("finished", win_method)
        assert with_rounds.json()["forfeited_athlete_id"] == match["athlete_red_id"]

        without_rounds = _correct(client, match, [], winner_id=blue, win_method=win_method)
        assert without_rounds.status_code == 200
        assert (without_rounds.json()["status"], without_rounds.json()["round_scores"]) == ("walkover", [])


def test_caso_4_a_forfeit_can_be_corrected_but_automatic_results_and_pending_matches_cannot(client, db_session, started_bracket):
    [[forfeited, other_semifinal], [final]] = started_bracket(4)
    red, blue = forfeited["athlete_red_id"], forfeited["athlete_blue_id"]
    client.post(f"/api/v1/matches/{forfeited['id']}/forfeit", json={"athlete_id": red})

    blue_wins_on_rounds = [(10, 5), (5, 10), (5, 10)]
    resp = _correct(client, forfeited, blue_wins_on_rounds, winner_id=None)
    assert resp.status_code == 200
    assert (resp.json()["status"], resp.json()["winner_id"]) == ("finished", blue)

    assert _get(client, other_semifinal)["status"] == "pending"
    assert _correct(client, other_semifinal, [(10, 5), (10, 5)]).status_code == 409
    automatic_walkover_without_forfeited_athlete = db_session.get(Match, other_semifinal["id"])
    automatic_walkover_without_forfeited_athlete.status = MatchStatus.WALKOVER
    automatic_walkover_without_forfeited_athlete.finished_at = None
    final_row = db_session.get(Match, final["id"])
    db_session.commit()
    assert _correct(client, other_semifinal, [], winner_id=other_semifinal["athlete_red_id"], win_method="withdrawal").status_code == 409
    for status in (MatchStatus.NO_CONTEST, MatchStatus.BYE):
        final_row.status = status
        db_session.commit()
        assert _correct(client, final, [], winner_id=blue, win_method="withdrawal").status_code == 409, status


def test_casos_5_6_14_the_window_finished_at_and_a_finished_tournament_close_the_corrections(client, clock, db_session, finished_semifinal):
    [semifinals, _] = finished_semifinal
    match = semifinals[0]
    clock.advance(minutes=30)
    right_at_the_window_limit = _correct(client, match, [(8, 5), (9, 4)])
    assert right_at_the_window_limit.status_code == 200

    clock.advance(minutes=1)
    resp = _correct(client, match, [(8, 5), (9, 4)])
    assert (resp.status_code, resp.json()["detail"]) == (409, "Pasó el plazo para corregir este combate")
    db_session.query(Tournament).update({"correction_window_minutes": 60})
    db_session.commit()
    assert _correct(client, match, [(8, 5), (9, 4)]).status_code == 200

    db_session.query(Tournament).update({"stored_status": TournamentStatus.FINISHED})
    db_session.commit()
    assert _correct(client, match, [(8, 5), (9, 4)]).status_code == 409
    db_session.query(Tournament).update({"stored_status": TournamentStatus.IN_PROGRESS})
    result_from_before_0_11_has_no_finished_at = db_session.get(Match, match["id"])
    result_from_before_0_11_has_no_finished_at.finished_at = None
    db_session.commit()
    assert _correct(client, match, [(8, 5), (9, 4)]).status_code == 409


def test_casos_7_8_9_a_new_winner_resets_the_inspection_of_its_side_and_once_the_next_match_was_fought_only_the_rounds_change(
    client, score_rounds, started_bracket, category
):
    [semifinals, [final]] = started_bracket(4)
    score_rounds(client, semifinals[0]["id"], (10, 5), (10, 5))
    score_rounds(client, semifinals[1]["id"], (10, 5), (10, 5))
    client.post(f"/api/v1/matches/{final['id']}/call")
    client.put(f"/api/v1/matches/{final['id']}/inspection", json={"red_inspected": True, "blue_inspected": True})
    assert _get(client, final)["phase"] == "ready"

    assert _correct(client, semifinals[0], [(5, 10), (5, 10)]).status_code == 200
    after = _get(client, final)
    assert (after["red_inspected"], after["blue_inspected"], after["phase"]) == (False, True, "called")
    assert after["athlete_red_id"] == semifinals[0]["athlete_blue_id"]
    assert _correct(client, semifinals[1], [(5, 10), (5, 10)]).status_code == 200
    after = _get(client, final)
    assert (after["red_inspected"], after["blue_inspected"], after["phase"]) == (False, False, "called")
    assert after["athlete_blue_id"] == semifinals[1]["athlete_blue_id"]

    def podium():
        podiums = client.get(f"/api/v1/tournaments/{category['tournament_id']}/podiums").json()
        return next(p for p in podiums if p["category_id"] == category["id"])

    score_rounds(client, final["id"], (10, 5), (10, 5))
    assert podium()["gold"]["id"] == after["athlete_red_id"]
    assert _correct(client, final, [(5, 10), (5, 10)]).status_code == 200
    assert (podium()["gold"]["id"], podium()["silver"]["id"]) == (after["athlete_blue_id"], after["athlete_red_id"])

    assert _correct(client, semifinals[0], [(10, 5), (10, 5)]).status_code == 409
    assert _get(client, semifinals[0])["winner_id"] == semifinals[0]["athlete_blue_id"]
    assert len(_log(client, semifinals[0]).json()) == 1
    assert _correct(client, semifinals[0], [(5, 10), (4, 9)]).status_code == 200


def test_caso_8_a_next_match_resolved_by_walkover_also_blocks(client, db_session, started_bracket, score_rounds):
    [semifinals, [final]] = started_bracket(4)
    row = db_session.get(Match, semifinals[1]["id"])
    row.status, row.athlete_red_id, row.athlete_blue_id = MatchStatus.NO_CONTEST, None, None
    db_session.commit()
    score_rounds(client, semifinals[0]["id"], (10, 5), (10, 5))
    assert _get(client, final)["status"] == "walkover"

    assert _correct(client, semifinals[0], [(5, 10), (5, 10)]).status_code == 409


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
