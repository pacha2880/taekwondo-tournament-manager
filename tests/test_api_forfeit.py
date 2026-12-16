import pytest

from app.models import Match, MatchStatus, Registration, Tournament, TournamentStatus
from app.services.brackets import generate_exhibition_bracket


@pytest.fixture()
def started(started_bracket):
    return started_bracket


def _forfeit(client, match, athlete_id):
    return client.post(f"/api/v1/matches/{match['id']}/forfeit", json={"athlete_id": athlete_id})


def _undo(client, match):
    return client.delete(f"/api/v1/matches/{match['id']}/forfeit")


def _get(client, match):
    return client.get(f"/api/v1/matches/{match['id']}").json()


def _as_no_contest_with_both_sides_disqualified(db_session, match):
    row = db_session.get(Match, match["id"])
    row.status, row.athlete_red_id, row.athlete_blue_id = MatchStatus.NO_CONTEST, None, None
    db_session.commit()


def test_forfeit_gives_a_walkover_to_the_other_athlete_who_advances_and_undo_brings_it_back(client, started, score_rounds):
    [[first, second], [final]] = started(4)

    without_both = _forfeit(client, final, 1)
    assert without_both.status_code == 409
    assert without_both.json()["detail"] == "El combate todavía no tiene ambos atletas definidos"
    athlete_of_another_match = second["athlete_red_id"]
    assert _forfeit(client, first, athlete_of_another_match).status_code == 422
    assert _get(client, first)["status"] == "pending"

    resp = _forfeit(client, first, first["athlete_red_id"])

    assert resp.status_code == 200
    result = resp.json()
    assert (result["status"], result["winner_id"], result["forfeited_athlete_id"]) == (
        "walkover",
        first["athlete_blue_id"],
        first["athlete_red_id"],
    )
    assert result["winner_name"] == result["athlete_blue_name"]
    assert first["slot"] % 2 == 0
    assert _get(client, final)["athlete_red_id"] == first["athlete_blue_id"]
    forfeit_twice = _forfeit(client, first, first["athlete_red_id"])
    assert forfeit_twice.status_code == 409

    _forfeit(client, second, second["athlete_red_id"])
    assert second["slot"] % 2 == 1
    assert _get(client, final)["athlete_blue_id"] == second["athlete_blue_id"]
    undone = _undo(client, second)
    assert undone.status_code == 200
    result = undone.json()
    assert (result["status"], result["winner_id"], result["forfeited_athlete_id"]) == ("pending", None, None)
    assert result["athlete_red_name"] is not None
    assert _get(client, final)["athlete_blue_id"] is None

    _forfeit(client, second, second["athlete_red_id"])
    score_rounds(client, final["id"], (10, 5))
    assert _undo(client, first).status_code == 409
    assert _get(client, first)["status"] == "walkover"

    client.post(f"/api/v1/matches/{final['id']}/rounds", json={"round_number": 2, "red_points": 10, "blue_points": 5})
    assert _forfeit(client, final, first["athlete_blue_id"]).status_code == 409
    nothing = _undo(client, final)
    assert nothing.status_code == 409
    assert nothing.json()["detail"] == "Este combate no tiene un retiro para deshacer"
    assert client.post("/api/v1/matches/9999/forfeit", json={"athlete_id": 1}).status_code == 404
    assert client.delete("/api/v1/matches/9999/forfeit").status_code == 404


def test_the_winner_of_a_forfeit_facing_a_no_contest_wins_the_next_match_by_automatic_walkover(client, db_session, started):
    [[first, second], [final]] = started(4)
    _as_no_contest_with_both_sides_disqualified(db_session, second)
    pending_without_forfeit = _undo(client, first)

    _forfeit(client, first, first["athlete_red_id"])

    assert pending_without_forfeit.status_code == 409
    assert pending_without_forfeit.json()["detail"] == "Este combate no tiene un retiro para deshacer"
    result = _get(client, final)
    assert (result["status"], result["winner_id"], result["forfeited_athlete_id"]) == (
        "walkover",
        first["athlete_blue_id"],
        None,
    )
    automatic_walkover = final
    assert _forfeit(client, automatic_walkover, first["athlete_blue_id"]).status_code == 409
    undo_once_the_next_match_is_resolved = _undo(client, first)
    assert undo_once_the_next_match_is_resolved.status_code == 409
    assert _get(client, final)["status"] == "walkover"


def test_forfeit_of_a_bye_is_409(client, started):
    [first_round, _] = started(3)
    bye = next(m for m in first_round if m["status"] == "bye")

    assert _forfeit(client, bye, bye["athlete_red_id"] or bye["athlete_blue_id"]).status_code == 409


def test_forfeit_works_in_an_exhibition_bracket_and_needs_the_tournament_in_progress(client, db_session, tournament, started):
    [[semifinal, _], _] = started(4)
    athlete_ids = [r.athlete_id for r in db_session.query(Registration)]
    bracket = generate_exhibition_bracket(db_session, db_session.get(Tournament, tournament["id"]), athlete_ids, None)
    db_session.commit()
    first = next(m for m in bracket.matches if m.round_number == 1)
    red, blue = first.athlete_red_id, first.athlete_blue_id

    resp = client.post(f"/api/v1/matches/{first.id}/forfeit", json={"athlete_id": red})

    assert resp.status_code == 200
    assert (resp.json()["status"], resp.json()["winner_id"]) == ("walkover", blue)
    assert client.delete(f"/api/v1/matches/{first.id}/forfeit").json()["status"] == "pending"

    db_session.query(Tournament).update({"stored_status": TournamentStatus.FINISHED})
    db_session.commit()

    assert _forfeit(client, semifinal, semifinal["athlete_red_id"]).status_code == 409
    assert _undo(client, semifinal).status_code == 409
