"""Podios: oro, plata y un solo bronce por categoría con competencia, y campeón sin pelea."""

import pytest

from app.models import Registration, WeighInStatus


@pytest.fixture()
def start_with(client, club, category, tournament, register_n_athletes, set_tournament_status, generate_bracket, db_session):
    """Inscribe `n` atletas, descalifica a los de los índices dados e inicia el torneo (sortea la llave)."""

    def _start(n, disqualified=()):
        registrations = register_n_athletes(client, club, category, n)
        set_tournament_status(client, tournament["id"], "weigh_in")
        for index in disqualified:
            db_session.get(Registration, registrations[index]["id"]).weigh_in_status = WeighInStatus.DISQUALIFIED
        db_session.commit()
        generate_bracket(client, category)
        return [r["athlete_id"] for r in registrations]

    return _start


@pytest.fixture()
def podium(client, category, tournament):
    def _podium():
        resp = client.get(f"/api/v1/tournaments/{tournament['id']}/podiums")
        assert resp.status_code == 200
        return next(p for p in resp.json() if p["category_id"] == category["id"])

    return _podium


@pytest.fixture()
def play_round(client, category, score_rounds):
    """Juega los combates listos de una ronda; en cada uno gana el lado `winner_side` (`red` o `blue`)."""

    def _play(round_number, winner_side="red"):
        matches = client.get(f"/api/v1/categories/{category['id']}/bracket").json()["matches"]
        for match in matches:
            ready = match["athlete_red_id"] and match["athlete_blue_id"] and match["status"] == "pending"
            if match["round_number"] == round_number and ready:
                scores = [(10, 0)] * 2 if winner_side == "red" else [(0, 10)] * 2
                score_rounds(client, match["id"], *scores)
        return client.get(f"/api/v1/categories/{category['id']}/bracket").json()["matches"]

    return _play


def _ids(podium):
    return [podium[medal] and podium[medal]["id"] for medal in ("gold", "silver", "bronze")]


def _loser_of_semifinal_won_by(matches, champion_id):
    semifinal = next(m for m in matches if m["round_number"] == 1 and m["winner_id"] == champion_id)
    return next(a for a in (semifinal["athlete_red_id"], semifinal["athlete_blue_id"]) if a != champion_id)


def test_the_only_cleared_registrant_is_champion_without_a_fight(start_with, podium):
    [athlete_id] = start_with(1)

    result = podium()

    assert _ids(result) == [athlete_id, None, None]
    assert result["without_fight"] is True
    assert result["gold"].keys() == {"id", "name", "club_id", "club_name"}


def test_the_only_registrant_disqualified_has_no_podium(start_with, podium):
    start_with(1, disqualified=[0])

    result = podium()

    assert _ids(result) == [None, None, None]
    assert result["without_fight"] is False


def test_a_played_bracket_of_two_has_gold_and_silver_and_no_bronze(start_with, play_round, podium):
    start_with(2)
    [final] = play_round(1)

    result = podium()

    loser = final["athlete_blue_id"]
    assert _ids(result) == [final["winner_id"], loser, None]
    assert result["without_fight"] is False


def test_the_podium_is_empty_until_the_final_is_played(start_with, play_round, podium):
    start_with(4)
    play_round(1)

    assert _ids(podium()) == [None, None, None]


@pytest.mark.parametrize("final_winner", ["red", "blue"])
def test_the_bronze_of_a_bracket_of_four_is_who_lost_to_the_champion_in_the_semifinal(
    start_with, play_round, podium, final_winner
):
    start_with(4)
    play_round(1)
    matches = play_round(2, final_winner)
    final = next(m for m in matches if m["round_number"] == 2)

    gold, silver, bronze = _ids(podium())

    assert gold == final["winner_id"]
    assert silver == next(a for a in (final["athlete_red_id"], final["athlete_blue_id"]) if a != gold)
    assert bronze == _loser_of_semifinal_won_by(matches, gold)
    assert len({gold, silver, bronze}) == 3


@pytest.mark.parametrize("final_winner", ["red", "blue"])
def test_in_a_bracket_of_three_the_bronze_is_who_lost_the_only_semifinal_fought(
    start_with, play_round, podium, final_winner
):
    start_with(3)
    matches = play_round(1)
    [fought] = [m for m in matches if m["round_number"] == 1 and m["status"] == "finished"]
    matches = play_round(2, final_winner)

    gold, silver, bronze = _ids(podium())

    assert bronze == next(a for a in (fought["athlete_red_id"], fought["athlete_blue_id"]) if a != fought["winner_id"])
    assert None not in (gold, silver, bronze) and len({gold, silver, bronze}) == 3


def test_the_last_enabled_athlete_of_a_bracket_is_champion_without_a_fight(start_with, podium):
    athlete_ids = start_with(4, disqualified=[1, 2, 3])

    result = podium()

    assert _ids(result) == [athlete_ids[0], None, None]
    assert result["without_fight"] is True


def test_a_bracket_where_everyone_is_disqualified_has_no_podium(start_with, podium):
    start_with(4, disqualified=[0, 1, 2, 3])

    result = podium()

    assert _ids(result) == [None, None, None]
    assert result["without_fight"] is False


def test_festival_categories_have_no_podium(client, tournament, start_with, podium):
    start_with(1)
    categories = client.get("/api/v1/categories", params={"tournament_id": tournament["id"]}).json()

    listed = [p["category_id"] for p in client.get(f"/api/v1/tournaments/{tournament['id']}/podiums").json()]

    assert listed == [c["id"] for c in categories if not c["is_festival"]]


def test_podiums_are_not_available_before_the_tournament_starts(client, tournament, set_tournament_status):
    url = f"/api/v1/tournaments/{tournament['id']}/podiums"
    assert client.get(url).status_code == 409
    set_tournament_status(client, tournament["id"], "weigh_in")

    resp = client.get(url)

    assert resp.status_code == 409
    assert resp.json()["detail"] == "Los resultados se conocen desde que empieza el torneo"


def test_podiums_stay_available_once_the_tournament_is_finished(client, tournament, set_tournament_status):
    set_tournament_status(client, tournament["id"], "finished")

    assert client.get(f"/api/v1/tournaments/{tournament['id']}/podiums").status_code == 200


def test_podiums_of_a_draft_tournament_are_not_found_without_token(anon_client, draft_tournament):
    assert anon_client.get(f"/api/v1/tournaments/{draft_tournament['id']}/podiums").status_code == 404


def test_podiums_of_a_missing_tournament_are_not_found(anon_client):
    assert anon_client.get("/api/v1/tournaments/99999/podiums").status_code == 404


def test_anyone_can_read_the_podiums_of_a_tournament_in_progress(anon_client, client, tournament, set_tournament_status):
    set_tournament_status(client, tournament["id"], "in_progress")

    assert anon_client.get(f"/api/v1/tournaments/{tournament['id']}/podiums").status_code == 200
