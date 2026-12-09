"""Lesión, abandono, descalificación de la mesa y motivo de la victoria (0.12.0, docs/BACKLOG.md)."""

import pytest

from app.models import Match, MatchStatus


def _forfeit(client, match, athlete_id, win_method=None):
    body = {"athlete_id": athlete_id}
    if win_method:
        body["win_method"] = win_method
    return client.post(f"/api/v1/matches/{match['id']}/forfeit", json=body)


def _get(client, match):
    return client.get(f"/api/v1/matches/{match['id']}").json()


def test_caso_1_abandonment_with_rounds_keeps_them_and_the_rival_wins(client, started_bracket, score_rounds):
    [semifinals, [final]] = started_bracket(4)
    match = semifinals[0]
    score_rounds(client, match["id"], (10, 5))

    resp = _forfeit(client, match, match["athlete_blue_id"])

    assert resp.status_code == 200
    result = resp.json()
    assert (result["status"], result["winner_id"], result["win_method"], result["forfeited_athlete_id"]) == (
        "finished",
        match["athlete_red_id"],
        "withdrawal",
        match["athlete_blue_id"],
    )
    assert len(result["round_scores"]) == 1
    assert result["finished_at"] is not None
    assert _get(client, final)["athlete_red_id"] == match["athlete_red_id"]


def test_caso_2_without_rounds_it_is_a_walkover_with_withdrawal(client, started_bracket):
    [semifinals, _] = started_bracket(4)

    result = _forfeit(client, semifinals[0], semifinals[0]["athlete_red_id"]).json()

    assert (result["status"], result["win_method"]) == ("walkover", "withdrawal")


@pytest.mark.parametrize("with_rounds", [False, True])
def test_caso_3_disqualification_by_the_table(client, started_bracket, score_rounds, with_rounds):
    [semifinals, _] = started_bracket(4)
    match = semifinals[0]
    if with_rounds:
        score_rounds(client, match["id"], (5, 10))

    result = _forfeit(client, match, match["athlete_red_id"], "disqualification").json()

    assert result["win_method"] == "disqualification"
    assert result["status"] == ("finished" if with_rounds else "walkover")
    assert result["winner_id"] == match["athlete_blue_id"]


def test_caso_3_withdrawal_is_accepted_explicitly_and_points_are_not(client, started_bracket):
    [semifinals, _] = started_bracket(4)

    assert _forfeit(client, semifinals[0], semifinals[0]["athlete_red_id"], "points").status_code == 422
    assert _forfeit(client, semifinals[0], semifinals[0]["athlete_red_id"], "withdrawal").status_code == 200


def test_caso_4_finished_without_both_athletes_or_athlete_of_another_match(client, started_bracket, score_rounds):
    [semifinals, [final]] = started_bracket(4)
    score_rounds(client, semifinals[0]["id"], (10, 5), (10, 5))

    assert _forfeit(client, semifinals[0], semifinals[0]["athlete_red_id"]).status_code == 409
    assert _forfeit(client, final, 1).status_code == 409
    assert _forfeit(client, semifinals[1], semifinals[0]["athlete_red_id"]).status_code == 422


def test_caso_5_an_abandonment_with_rounds_counts_as_lost_fighting_and_takes_the_bronze(
    client, started_bracket, score_rounds, category
):
    [semifinals, [final]] = started_bracket(4)
    _forfeit(client, semifinals[0], semifinals[0]["athlete_red_id"])  # semifinal del campeón: retiro sin rounds
    score_rounds(client, semifinals[1]["id"], (10, 5))
    _forfeit(client, semifinals[1], semifinals[1]["athlete_red_id"])  # la otra: abandono con 1 round
    final = _get(client, final)
    score_rounds(client, final["id"], (10, 5), (10, 5))

    podiums = client.get(f"/api/v1/tournaments/{category['tournament_id']}/podiums").json()
    podium = next(p for p in podiums if p["category_id"] == category["id"])

    assert podium["gold"]["id"] == semifinals[0]["athlete_blue_id"]
    assert podium["silver"]["id"] == semifinals[1]["athlete_blue_id"]
    assert podium["bronze"]["id"] == semifinals[1]["athlete_red_id"]  # perdió peleando; el del retiro sin rounds no lleva


def test_caso_6_undoing_an_abandonment_with_rounds_goes_back_to_pending_with_its_rounds(client, started_bracket, score_rounds):
    [semifinals, [final]] = started_bracket(4)
    match = semifinals[0]
    score_rounds(client, match["id"], (10, 5))
    _forfeit(client, match, match["athlete_blue_id"])

    resp = client.delete(f"/api/v1/matches/{match['id']}/forfeit")

    assert resp.status_code == 200
    result = resp.json()
    assert (result["status"], result["winner_id"], result["win_method"], result["forfeited_athlete_id"]) == ("pending", None, None, None)
    assert len(result["round_scores"]) == 1
    assert _get(client, final)["athlete_red_id"] is None


def test_caso_6_undo_is_409_if_the_next_match_has_rounds(client, started_bracket, score_rounds):
    [semifinals, [final]] = started_bracket(4)
    score_rounds(client, semifinals[0]["id"], (10, 5))
    _forfeit(client, semifinals[0], semifinals[0]["athlete_blue_id"])
    score_rounds(client, semifinals[1]["id"], (10, 5), (10, 5))
    score_rounds(client, final["id"], (10, 5))

    assert client.delete(f"/api/v1/matches/{semifinals[0]['id']}/forfeit").status_code == 409


def test_caso_7_a_disqualification_by_the_table_does_not_touch_the_registration(client, started_bracket):
    [semifinals, _] = started_bracket(4)
    red = semifinals[0]["athlete_red_id"]
    before = client.get("/api/v1/registrations", params={"tournament_id": 1}).json()

    _forfeit(client, semifinals[0], red, "disqualification")

    assert client.get("/api/v1/registrations", params={"tournament_id": 1}).json() == before
    assert _get(client, semifinals[0])["athlete_red_disqualified"] is False


def test_caso_8_a_deciding_round_ends_the_match_so_a_later_forfeit_is_409(client, started_bracket, score_rounds):
    [semifinals, _] = started_bracket(4)
    score_rounds(client, semifinals[0]["id"], (10, 5), (10, 5))

    assert _forfeit(client, semifinals[0], semifinals[0]["athlete_blue_id"], "disqualification").status_code == 409


def test_motivo_1_and_2_the_deciding_round_gives_points_and_a_match_in_course_has_none(client, started_bracket, score_rounds):
    [semifinals, _] = started_bracket(4)
    assert _get(client, semifinals[0])["win_method"] is None

    score_rounds(client, semifinals[0]["id"], (10, 5))
    assert _get(client, semifinals[0])["win_method"] is None
    score_rounds(client, semifinals[0]["id"], (10, 5))  # reenvío del round 1: 409, no cambia nada
    client.post(f"/api/v1/matches/{semifinals[0]['id']}/rounds", json={"round_number": 2, "red_points": 10, "blue_points": 5})

    assert _get(client, semifinals[0])["win_method"] == "points"


def test_motivo_5_bye_automatic_walkover_and_no_contest_have_no_method(client, db_session, started_bracket):
    [first_round, [final]] = started_bracket(3)
    bye = next(m for m in first_round if m["status"] == "bye")
    assert _get(client, bye)["win_method"] is None

    row = db_session.get(Match, final["id"])
    row.status = MatchStatus.WALKOVER  # automático: sin forfeited_athlete_id
    db_session.commit()
    assert _get(client, final)["win_method"] is None


def test_motivo_7_undoing_a_forfeit_clears_the_method(client, started_bracket):
    [semifinals, _] = started_bracket(4)
    _forfeit(client, semifinals[0], semifinals[0]["athlete_red_id"], "disqualification")

    assert client.delete(f"/api/v1/matches/{semifinals[0]['id']}/forfeit").json()["win_method"] is None


def test_who_recorded_the_result_is_stored_in_the_database(client, db_session, started_bracket, score_rounds):
    [semifinals, _] = started_bracket(4)
    score_rounds(client, semifinals[0]["id"], (10, 5))
    _forfeit(client, semifinals[1], semifinals[1]["athlete_red_id"])
    db_session.expire_all()

    assert db_session.get(Match, semifinals[0]["id"]).round_scores[0].recorded_by == "admin"
    assert db_session.get(Match, semifinals[1]["id"]).result_recorded_by == "admin"
