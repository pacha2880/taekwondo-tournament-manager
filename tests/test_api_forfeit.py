import pytest

from app.models import Match, MatchStatus, Registration, Tournament, TournamentStatus
from app.services.brackets import generate_exhibition_bracket
from tests.queue_scene import areas_of, assert_contiguous, category_areas, champion_ids, create_exhibition, enroll_field, find_match, queue_of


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


@pytest.fixture()
def start_in_area_1(client, tournament, find_category, set_tournament_status):
    def start(athletes_per_letter):
        first_area = areas_of(client, tournament["id"])[0]
        categories = enroll_field(client, find_category, tournament["id"], athletes_per_letter)
        _assign(client, tournament["id"], first_area["id"], list(categories.values()))
        set_tournament_status(client, tournament["id"], "in_progress")
        return categories, first_area

    return start


def _assign(client, tournament_id, area_id, categories):
    body = {"area_id": area_id, "category_ids": [category["id"] for category in categories]}
    assert client.put(f"/api/v1/tournaments/{tournament_id}/category-areas", json=body).status_code == 200


def _new_area(client, tournament_id):
    return client.post(f"/api/v1/tournaments/{tournament_id}/areas", json={"name": "Área 3", "color": "#FB8C00"}).json()


def _delete_area(client, area):
    assert client.delete(f"/api/v1/areas/{area['id']}").status_code == 204


def _ids(queue):
    return [match["id"] for match in queue]


def test_undo_after_its_area_was_deleted_returns_the_match_just_before_the_next_one(client, tournament, start_in_area_1):
    categories, first_area = start_in_area_1({"A": 4, "B": 4})
    second_area = areas_of(client, tournament["id"])[1]
    semifinal = find_match(queue_of(client, first_area["id"]), categories["A"], 1, 0)
    _forfeit(client, semifinal, semifinal["athlete_red_id"])
    _delete_area(client, first_area)
    before = queue_of(client, second_area["id"])
    final = find_match(before, categories["A"], 2)
    place = _ids(before).index(final["id"])

    undone = _undo(client, semifinal).json()

    after = queue_of(client, second_area["id"])
    assert (undone["area_id"], undone["queue_position"]) == (second_area["id"], final["queue_position"])
    assert _ids(after) == [*_ids(before)[:place], semifinal["id"], *_ids(before)[place:]]
    assert_contiguous(after)


def test_undo_follows_the_next_match_even_outside_the_area_of_its_category(client, tournament, start_in_area_1):
    categories, first_area = start_in_area_1({"A": 4})
    second_area = areas_of(client, tournament["id"])[1]
    third_area = _new_area(client, tournament["id"])
    queue = queue_of(client, first_area["id"])
    semifinal, final = find_match(queue, categories["A"], 1, 0), find_match(queue, categories["A"], 2)
    _forfeit(client, semifinal, semifinal["athlete_red_id"])
    _delete_area(client, first_area)
    client.post(f"/api/v1/matches/{final['id']}/move", json={"area_id": third_area["id"]})

    _undo(client, semifinal)

    assert category_areas(client, tournament["id"])[categories["A"]["id"]] == second_area["id"]
    assert _ids(queue_of(client, third_area["id"])) == [semifinal["id"], final["id"]]


def test_undo_of_a_final_goes_to_the_end_of_the_area_of_its_category_or_the_least_loaded(client, tournament, start_in_area_1):
    categories, first_area = start_in_area_1({"A": 2, "B": 2, "C": 2})
    second_area = areas_of(client, tournament["id"])[1]
    third_area = _new_area(client, tournament["id"])
    queue = queue_of(client, first_area["id"])
    with_area, without_area, other = (find_match(queue, categories[letter], 1) for letter in "ABC")
    for match in (with_area, without_area):
        _forfeit(client, match, match["athlete_red_id"])
    _delete_area(client, first_area)
    assert _ids(queue_of(client, second_area["id"])) == [other["id"]]
    _assign(client, tournament["id"], second_area["id"], [categories["A"]])

    _undo(client, with_area)
    _undo(client, without_area)

    assert _ids(queue_of(client, second_area["id"])) == [other["id"], with_area["id"]]
    assert _ids(queue_of(client, third_area["id"])) == [without_area["id"]]
    assert category_areas(client, tournament["id"])[categories["B"]["id"]] is None


def test_undo_of_an_exhibition_goes_to_the_least_loaded_area_and_a_tie_to_the_lowest_id(client, tournament, start_in_area_1):
    _, first_area = start_in_area_1({"A": 1, "B": 1})
    second_area = areas_of(client, tournament["id"])[1]
    _new_area(client, tournament["id"])
    bracket = create_exhibition(client, tournament["id"], champion_ids(client, tournament["id"]), area_id=first_area["id"])
    [match] = bracket["matches"]
    _forfeit(client, match, match["athlete_red_id"])
    _delete_area(client, first_area)

    _undo(client, match)

    assert _ids(queue_of(client, second_area["id"])) == [match["id"]]


def test_undo_of_a_semifinal_and_its_final_leaves_them_in_order_in_the_same_queue(client, tournament, start_in_area_1):
    categories, first_area = start_in_area_1({"A": 4})
    second_area = areas_of(client, tournament["id"])[1]
    queue = queue_of(client, first_area["id"])
    semifinals = [find_match(queue, categories["A"], 1, slot) for slot in (0, 1)]
    final = find_match(queue, categories["A"], 2)
    for match in semifinals:
        _forfeit(client, match, match["athlete_red_id"])
    _forfeit(client, final, semifinals[0]["athlete_blue_id"])
    _delete_area(client, first_area)

    for match in (final, semifinals[0]):
        assert _undo(client, match).status_code == 200

    assert _ids(queue_of(client, second_area["id"])) == [semifinals[0]["id"], final["id"]]


def test_undo_keeps_the_number_when_the_area_was_not_deleted(client, start_in_area_1):
    categories, first_area = start_in_area_1({"A": 4, "B": 4})
    before = queue_of(client, first_area["id"])
    semifinal = find_match(before, categories["A"], 1, 0)
    _forfeit(client, semifinal, semifinal["athlete_red_id"])

    _undo(client, semifinal)

    assert _ids(queue_of(client, first_area["id"])) == _ids(before)
