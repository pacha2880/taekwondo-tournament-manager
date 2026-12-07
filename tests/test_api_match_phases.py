"""Fases del combate e inspección, y hora real de fin (tablas «Fases del combate e inspección» y «Hora estimada», caso
11 y 12, de la 0.11.0 en docs/BACKLOG.md)."""

import pytest

from app.models import Match, MatchStatus, TournamentStatus


@pytest.fixture()
def started(client, club, category, register_n_athletes, generate_bracket):
    """Inscribe `n` atletas, inicia el torneo y devuelve las rondas de la llave: `rounds[0]` es la primera."""

    def _start(n):
        register_n_athletes(client, club, category, n)
        matches = generate_bracket(client, category).json()["matches"]
        return [[m for m in matches if m["round_number"] == r] for r in range(1, max(m["round_number"] for m in matches) + 1)]

    return _start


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


def test_caso_1_match_read_has_phase_and_inspection_marks(client, started):
    [semifinals, _] = started(4)

    read = _get(client, semifinals[0])

    assert (read["phase"], read["red_inspected"], read["blue_inspected"], read["status"]) == (
        "pending",
        False,
        False,
        "pending",
    )


def test_caso_2_call_a_pending_match_with_both_athletes(client, started):
    [semifinals, _] = started(4)

    resp = _call(client, semifinals[0])
    _call(client, semifinals[1])

    assert resp.status_code == 200
    assert resp.json()["phase"] == "called"
    assert _phase_of(client, semifinals[1])[0] == "called"


def test_caso_3_call_a_match_with_a_side_to_be_defined_is_409(client, started):
    [_, [final]] = started(4)

    assert _call(client, final).status_code == 409
    assert _get(client, final)["phase"] == "pending"


def test_caso_4_call_an_already_called_ready_in_progress_or_finished_match_is_409(client, started, score_rounds):
    [semifinals, *_] = started(8)
    called, ready, in_progress, finished = semifinals
    _call(client, called)
    _call(client, ready)
    _inspect(client, ready, red_inspected=True, blue_inspected=True)
    score_rounds(client, in_progress["id"], (10, 5))
    score_rounds(client, finished["id"], (10, 5), (10, 5))

    for match in (called, ready, in_progress, finished):
        assert _call(client, match).status_code == 409, match["id"]
    assert _phase_of(client, ready)[0] == "ready"


def test_caso_5_mark_red_in_a_called_match(client, started):
    [semifinals, _] = started(4)
    _call(client, semifinals[0])

    resp = _inspect(client, semifinals[0], red_inspected=True)

    assert resp.status_code == 200
    assert (resp.json()["phase"], resp.json()["red_inspected"], resp.json()["blue_inspected"]) == ("called", True, False)


def test_caso_6_marking_the_second_side_makes_it_ready(client, started):
    [semifinals, _] = started(4)
    _call(client, semifinals[0])
    _inspect(client, semifinals[0], red_inspected=True)

    resp = _inspect(client, semifinals[0], blue_inspected=True)

    assert (resp.json()["phase"], resp.json()["red_inspected"], resp.json()["blue_inspected"]) == ("ready", True, True)


def test_caso_6_both_sides_in_one_request_make_it_ready(client, started):
    [semifinals, _] = started(4)
    _call(client, semifinals[0])

    resp = _inspect(client, semifinals[0], red_inspected=True, blue_inspected=True)

    assert resp.json()["phase"] == "ready"


def test_caso_7_unmarking_a_side_of_a_ready_match_goes_back_to_called(client, started):
    [semifinals, _] = started(4)
    _call(client, semifinals[0])
    _inspect(client, semifinals[0], red_inspected=True, blue_inspected=True)

    resp = _inspect(client, semifinals[0], red_inspected=False)

    assert (resp.json()["phase"], resp.json()["red_inspected"], resp.json()["blue_inspected"]) == ("called", False, True)


def test_caso_8_mark_in_a_pending_in_progress_or_finished_match_is_409(client, started, score_rounds):
    [semifinals, *_] = started(8)
    pending, called_with_rounds, finished, _ = semifinals
    _call(client, called_with_rounds)
    score_rounds(client, called_with_rounds["id"], (10, 5))
    score_rounds(client, finished["id"], (10, 5), (10, 5))

    for match in (pending, called_with_rounds, finished):
        assert _inspect(client, match, red_inspected=True).status_code == 409, match["id"]
    assert _phase_of(client, pending) == ("pending", False, False)
    assert _phase_of(client, called_with_rounds)[1] is False


def test_caso_9_undo_call_of_a_called_or_ready_match_without_rounds(client, started):
    [semifinals, _] = started(4)
    _call(client, semifinals[0])
    _call(client, semifinals[1])
    _inspect(client, semifinals[1], red_inspected=True, blue_inspected=True)

    for match in semifinals:
        resp = _undo_call(client, match)
        assert resp.status_code == 200
        assert (resp.json()["phase"], resp.json()["red_inspected"], resp.json()["blue_inspected"]) == (
            "pending",
            False,
            False,
        )


def test_caso_9_undo_call_with_rounds_or_without_call_is_409(client, started, score_rounds):
    [semifinals, _] = started(4)
    _call(client, semifinals[0])
    score_rounds(client, semifinals[0]["id"], (10, 5))

    assert _undo_call(client, semifinals[0]).status_code == 409
    assert _undo_call(client, semifinals[1]).status_code == 409
    assert _get(client, semifinals[0])["phase"] == "called"


def test_caso_10_first_round_keeps_the_phase_and_puts_the_match_in_progress(client, started, score_rounds):
    [semifinals, _] = started(4)
    _call(client, semifinals[0])

    score_rounds(client, semifinals[0]["id"], (10, 5))

    read = _get(client, semifinals[0])
    assert (read["status"], read["phase"], len(read["round_scores"])) == ("pending", "called", 1)


def test_caso_11_a_round_is_accepted_in_a_match_that_was_not_called(client, started, score_rounds):
    [semifinals, _] = started(4)

    [resp] = score_rounds(client, semifinals[0]["id"], (10, 5))

    assert resp.status_code == 201


def test_caso_12_forfeit_of_a_called_match_is_a_walkover_for_the_rival(client, started):
    [semifinals, _] = started(4)
    match = semifinals[0]
    _call(client, match)

    resp = client.post(_url(match, "forfeit"), json={"athlete_id": match["athlete_red_id"]})

    assert resp.status_code == 200
    assert (resp.json()["status"], resp.json()["winner_id"]) == ("walkover", match["athlete_blue_id"])


@pytest.mark.parametrize("final_status", [MatchStatus.FINISHED, MatchStatus.WALKOVER, MatchStatus.BYE, MatchStatus.NO_CONTEST])
def test_caso_13_a_finished_match_has_no_phase(client, db_session, started, final_status):
    [semifinals, _] = started(4)
    match = semifinals[0]
    _call(client, match)
    row = db_session.get(Match, match["id"])
    row.status = final_status
    db_session.commit()

    assert _get(client, match)["phase"] is None


def test_caso_13_undoing_a_forfeit_brings_back_the_stored_phase(client, started):
    [semifinals, _] = started(4)
    match = semifinals[0]
    _call(client, match)
    client.post(_url(match, "forfeit"), json={"athlete_id": match["athlete_red_id"]})
    assert _get(client, match)["phase"] is None

    client.delete(_url(match, "forfeit"))

    assert _get(client, match)["phase"] == "called"


def test_phases_need_an_admin_token_and_an_existing_match(client, anon_client, started):
    [semifinals, _] = started(4)

    assert anon_client.post(_url(semifinals[0], "call")).status_code == 401
    assert anon_client.delete(_url(semifinals[0], "call")).status_code == 401
    assert anon_client.put(_url(semifinals[0], "inspection"), json={}).status_code == 401
    assert client.post("/api/v1/matches/999999/call").status_code == 404
    assert client.delete("/api/v1/matches/999999/call").status_code == 404
    assert client.put("/api/v1/matches/999999/inspection", json={}).status_code == 404


def test_phases_only_work_with_the_tournament_in_progress(client, db_session, started):
    [semifinals, _] = started(4)
    _call(client, semifinals[0])
    tournament = db_session.get(Match, semifinals[0]["id"]).bracket.tournament
    tournament.stored_status = TournamentStatus.FINISHED
    db_session.commit()

    assert _call(client, semifinals[1]).status_code == 409
    assert _inspect(client, semifinals[0], red_inspected=True).status_code == 409
    assert _undo_call(client, semifinals[0]).status_code == 409


def test_caso_11_hora_real_de_fin_finishing_round_sets_it_and_a_partial_round_does_not(client, clock, started, score_rounds):
    [semifinals, _] = started(4)
    match = semifinals[0]

    score_rounds(client, match["id"], (10, 5))
    assert _get(client, match)["finished_at"] is None
    clock.advance(minutes=7)
    score_rounds_second = client.post(
        _url(match, "rounds"), json={"round_number": 2, "red_points": 10, "blue_points": 5}
    )

    assert score_rounds_second.status_code == 201
    assert _get(client, match)["finished_at"].startswith("2025-11-01T12:07:00")


def test_caso_11_hora_real_de_fin_forfeit_sets_it(client, clock, started):
    [semifinals, _] = started(4)
    match = semifinals[0]
    clock.advance(minutes=3)

    client.post(_url(match, "forfeit"), json={"athlete_id": match["athlete_red_id"]})

    assert _get(client, match)["finished_at"].startswith("2025-11-01T12:03:00")


def test_caso_11_hora_real_de_fin_automatic_walkovers_and_byes_have_none(client, started):
    rounds = started(3)

    assert all(match["finished_at"] is None for round_matches in rounds for match in round_matches)
    for round_matches in rounds:
        for match in round_matches:
            assert _get(client, match)["finished_at"] is None


def test_caso_12_undoing_a_forfeit_clears_finished_at(client, started):
    [semifinals, _] = started(4)
    match = semifinals[0]
    client.post(_url(match, "forfeit"), json={"athlete_id": match["athlete_red_id"]})
    assert _get(client, match)["finished_at"] is not None

    client.delete(_url(match, "forfeit"))

    assert _get(client, match)["finished_at"] is None


def test_undoing_a_forfeit_resets_the_phase_of_the_next_match(client, started):
    [semifinals, [final]] = started(4)
    client.post(_url(semifinals[0], "forfeit"), json={"athlete_id": semifinals[0]["athlete_red_id"]})
    client.post(_url(semifinals[1], "forfeit"), json={"athlete_id": semifinals[1]["athlete_red_id"]})
    _call(client, final)
    _inspect(client, final, red_inspected=True, blue_inspected=True)
    assert _phase_of(client, final)[0] == "ready"

    # El siguiente combate tiene rounds vacíos: el retiro se puede deshacer y la final pierde un lado.
    assert client.delete(_url(semifinals[0], "forfeit")).status_code == 200

    assert _phase_of(client, final) == ("pending", False, False)
