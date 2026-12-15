"""Podios: oro, plata y un solo bronce por categoría con competencia; retiros, descalificados y campeón sin pelea."""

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
def matches(client, category):
    return lambda: client.get(f"/api/v1/categories/{category['id']}/bracket").json()["matches"]


@pytest.fixture()
def play(client, matches, score_rounds):
    """Juega el combate `match` (de `matches()`) con dos rounds para `winner_id`."""

    def _play(match, winner_id):
        scores = [(10, 0)] * 2 if match["athlete_red_id"] == winner_id else [(0, 10)] * 2
        assert score_rounds(client, match["id"], *scores)[-1].status_code == 201

    return _play


@pytest.fixture()
def play_round(matches, play):
    """Juega los combates listos de una ronda; en cada uno gana el lado rojo."""

    def _play_round(round_number):
        for match in matches():
            ready = match["athlete_red_id"] and match["athlete_blue_id"] and match["status"] == "pending"
            if match["round_number"] == round_number and ready:
                play(match, match["athlete_red_id"])

    return _play_round


@pytest.fixture()
def forfeit(client):
    def _forfeit(match, athlete_id):
        assert client.post(f"/api/v1/matches/{match['id']}/forfeit", json={"athlete_id": athlete_id}).status_code == 200

    return _forfeit


@pytest.fixture()
def results(client, podium, tournament):
    """(ids de oro, plata y bronce, `without_fight`, (puntos, oros, platas, bronces, sin pelea) del ranking, candidatos
    a exhibición): todo lo que cambia con la regla de medallas. Hay un solo club."""

    def _results():
        found = podium()
        ranking = client.get(f"/api/v1/tournaments/{tournament['id']}/ranking").json()
        candidates = client.get(f"/api/v1/tournaments/{tournament['id']}/exhibition-candidates").json()
        points = [(c["points"], c["gold"], c["silver"], c["bronze"], c["without_fight"]) for c in ranking]
        return (
            [found[medal] and found[medal]["id"] for medal in ("gold", "silver", "bronze")],
            found["without_fight"],
            points,
            [c["id"] for c in candidates],
        )

    return _results


def test_the_podium_athletes_have_name_and_club(start_with, podium):
    [athlete_id] = start_with(1)

    assert podium()["gold"].keys() == {"id", "name", "club_id", "club_name"}
    assert podium()["gold"]["id"] == athlete_id


def test_a_played_bracket_of_two_has_gold_and_silver_and_no_bronze(start_with, play_round, matches, results):
    start_with(2)
    play_round(1)
    [final] = matches()

    # Un campeón que peleó suma como oro y no es candidato a exhibición.
    assert results() == ([final["winner_id"], final["athlete_blue_id"], None], False, [(10, 1, 1, 0, 0)], [])


def test_the_podium_is_empty_until_the_final_is_played(start_with, play_round, results):
    start_with(4)
    play_round(1)

    assert results() == ([None, None, None], False, [], [])


@pytest.mark.parametrize("final_winner", ["red", "blue"])
def test_the_bronze_of_a_bracket_of_four_is_who_lost_to_the_champion_in_the_semifinal(
    start_with, play_round, matches, play, results, final_winner
):
    start_with(4)
    play_round(1)
    final = next(m for m in matches() if m["round_number"] == 2)
    champion = final[f"athlete_{final_winner}_id"]
    play(final, champion)

    ids, without_fight, ranking, candidates = results()

    semifinal = next(m for m in matches() if m["round_number"] == 1 and m["winner_id"] == champion)
    runner_up = next(a for a in (final["athlete_red_id"], final["athlete_blue_id"]) if a != champion)
    loser = next(a for a in (semifinal["athlete_red_id"], semifinal["athlete_blue_id"]) if a != champion)
    assert ids == [champion, runner_up, loser]
    assert (without_fight, ranking, candidates) == (False, [(11, 1, 1, 1, 0)], [])


def test_a_withdrawal_in_the_final_keeps_the_silver_and_the_bronze_is_who_lost_to_the_champion(
    start_with, play_round, matches, forfeit, results
):  # caso 1
    start_with(4)
    play_round(1)
    final = next(m for m in matches() if m["round_number"] == 2)

    forfeit(final, final["athlete_blue_id"])

    semifinals = [m for m in matches() if m["round_number"] == 1]
    ids, without_fight, ranking, candidates = results()
    assert ids == [final["athlete_red_id"], final["athlete_blue_id"], semifinals[0]["athlete_blue_id"]]
    assert (without_fight, ranking, candidates) == (False, [(11, 1, 1, 1, 0)], [])


def test_a_withdrawal_in_the_only_fight_gives_gold_and_silver_and_the_champion_is_not_a_candidate(
    start_with, matches, forfeit, results
):  # caso 2
    start_with(2)
    [final] = matches()

    forfeit(final, final["athlete_blue_id"])

    assert results() == (
        [final["athlete_red_id"], final["athlete_blue_id"], None],
        False,
        [(10, 1, 1, 0, 0)],
        [],
    )


def test_a_disqualified_rival_gives_gold_that_scores_as_gold_and_is_an_exhibition_candidate(start_with, results):
    athlete_ids = start_with(2, disqualified=[1])  # caso 3

    assert results() == ([athlete_ids[0], None, None], True, [(7, 1, 0, 0, 0)], [athlete_ids[0]])


def test_the_disqualified_champion_by_walkovers_of_a_bracket_of_four_is_gold_and_candidate(start_with, results):
    athlete_ids = start_with(4, disqualified=[1, 2, 3])

    assert results() == ([athlete_ids[0], None, None], True, [(7, 1, 0, 0, 0)], [athlete_ids[0]])


def test_a_disqualified_semifinal_rival_gives_the_silver_to_the_finalist_and_the_bronze_to_the_other_semifinal(
    start_with, play_round, matches, play, results
):  # caso 4
    start_with(4, disqualified=[3])
    [walkover] = [m for m in matches() if m["status"] == "walkover"]
    champion = walkover["winner_id"]
    play_round(1)
    final = next(m for m in matches() if m["round_number"] == 2)
    play(final, champion)

    other_semifinal = next(m for m in matches() if m["round_number"] == 1 and m["status"] == "finished")
    ids, without_fight, ranking, _ = results()
    assert ids == [champion, other_semifinal["winner_id"], next(
        a for a in (other_semifinal["athlete_red_id"], other_semifinal["athlete_blue_id"]) if a != other_semifinal["winner_id"]
    )]
    assert (without_fight, ranking) == (False, [(11, 1, 1, 1, 0)])


def test_a_withdrawal_in_the_semifinal_against_the_champion_gives_no_medal_and_the_bronze_to_the_other_semifinal(
    start_with, play_round, matches, play, forfeit, results
):  # caso 5
    start_with(4)
    first, second = (m for m in matches() if m["round_number"] == 1)
    forfeit(first, first["athlete_red_id"])
    champion = first["athlete_blue_id"]
    play(second, second["athlete_red_id"])
    final = next(m for m in matches() if m["round_number"] == 2)
    play(final, champion)

    ids, without_fight, ranking, candidates = results()

    assert ids == [champion, second["athlete_red_id"], second["athlete_blue_id"]]
    assert first["athlete_red_id"] not in ids
    assert (without_fight, ranking, candidates) == (False, [(11, 1, 1, 1, 0)], [])


def test_a_bracket_of_three_gives_the_bronze_to_who_lost_the_other_semifinal(
    start_with, matches, play, results
):  # caso 8
    start_with(3)
    [bye] = [m for m in matches() if m["status"] == "bye"]
    [semifinal] = [m for m in matches() if m["round_number"] == 1 and m["status"] == "pending"]
    champion = bye["winner_id"]
    play(semifinal, semifinal["athlete_red_id"])
    final = next(m for m in matches() if m["round_number"] == 2)
    play(final, champion)

    ids, without_fight, ranking, candidates = results()

    assert ids == [champion, semifinal["athlete_red_id"], semifinal["athlete_blue_id"]]
    assert (without_fight, ranking, candidates) == (False, [(11, 1, 1, 1, 0)], [])


def test_the_only_enabled_registrant_is_champion_without_a_bracket_and_scores_one_point(start_with, results):
    [athlete_id] = start_with(1)  # caso 7

    assert results() == ([athlete_id, None, None], True, [(1, 0, 0, 0, 1)], [athlete_id])


def test_the_only_registrant_disqualified_has_no_podium_and_scores_nothing(start_with, results):
    start_with(1, disqualified=[0])  # caso 7

    assert results() == ([None, None, None], False, [], [])


def test_a_bracket_where_everyone_is_disqualified_has_no_podium_and_scores_nothing(start_with, results):
    start_with(4, disqualified=[0, 1, 2, 3])  # caso 9

    assert results() == ([None, None, None], False, [], [])


def test_festival_categories_have_no_podium(client, tournament, start_with, podium):
    start_with(1)
    categories = client.get("/api/v1/categories", params={"tournament_id": tournament["id"]}).json()

    listed = [p["category_id"] for p in client.get(f"/api/v1/tournaments/{tournament['id']}/podiums").json()]

    assert listed == [c["id"] for c in categories if not c["is_festival"] and c["discipline"] == "sparring"]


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
