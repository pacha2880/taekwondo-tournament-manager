"""Ranking de clubes: puntos por medalla, sin pelea y Festival, con la tabla de puntos de cada torneo."""

import itertools

import pytest

_ci = itertools.count(8000000)


@pytest.fixture()
def new_club(client):
    return lambda name: client.post("/api/v1/clubs", json={"name": name}).json()["id"]


@pytest.fixture()
def enroll(client):
    """Crea un atleta del club y lo inscribe en la categoría; devuelve su id."""

    def _enroll(club_id, category_id, birth_date="2012-01-01"):
        ci = next(_ci)
        athlete = client.post(
            "/api/v1/athletes",
            json={
                "name": f"Atleta {ci}",
                "ci": str(ci),
                "birth_date": birth_date,
                "gender": "male",
                "grade": "kup_6",
                "weight_kg": 40,
                "club_id": club_id,
            },
        ).json()
        resp = client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category_id})
        assert resp.status_code == 201, resp.json()
        return athlete["id"]

    return _enroll


@pytest.fixture()
def festival_category(client):
    def _find(tournament_id):
        categories = client.get("/api/v1/categories", params={"tournament_id": tournament_id}).json()
        return next(c for c in categories if c["is_festival"] and c["gender"] == "male")

    return _find


@pytest.fixture()
def play_final(client, score_rounds):
    """Juega la única pelea de una llave de 2: gana el lado rojo. Devuelve (ganador, perdedor)."""

    def _play(category):
        [match] = client.get(f"/api/v1/categories/{category['id']}/bracket").json()["matches"]
        score_rounds(client, match["id"], (10, 0), (10, 0))
        return match["athlete_red_id"], match["athlete_blue_id"]

    return _play


def _ranking(client, tournament_id):
    resp = client.get(f"/api/v1/tournaments/{tournament_id}/ranking")
    assert resp.status_code == 200
    return [
        (c["club_name"], c["points"], c["gold"], c["silver"], c["bronze"], c["without_fight"], c["festival"])
        for c in resp.json()
    ]


def test_the_ranking_adds_the_default_points_of_each_medal(
    client, tournament, category, new_club, enroll, generate_bracket, play_final
):
    names = {}
    for name in ("Club Rojo", "Club Azul"):
        names[enroll(new_club(name), category["id"])] = name
    generate_bracket(client, category)

    winner, loser = play_final(category)

    assert _ranking(client, tournament["id"]) == [
        (names[winner], 7, 1, 0, 0, 0, 0),
        (names[loser], 3, 0, 1, 0, 0, 0),
    ]
    assert client.get(f"/api/v1/tournaments/{tournament['id']}").json()["points_gold"] == 7


def test_points_edited_in_draft_change_the_ranking(
    client, draft_tournament, set_tournament_status, find_category, new_club, enroll, generate_bracket, play_final
):
    points = {"points_gold": 10, "points_silver": 2, "points_bronze": 0, "points_without_fight": 4, "points_festival": 5}
    resp = client.patch(f"/api/v1/tournaments/{draft_tournament['id']}", json=points)
    assert resp.status_code == 200
    assert {k: resp.json()[k] for k in points} == points
    set_tournament_status(client, draft_tournament["id"], "registration_open")
    category = find_category(draft_tournament["id"], "male", "Cadete", "37.1–41 kg")
    names = {}
    for name in ("Club Rojo", "Club Azul"):
        names[enroll(new_club(name), category["id"])] = name
    generate_bracket(client, category)

    winner, loser = play_final(category)

    assert _ranking(client, draft_tournament["id"]) == [
        (names[winner], 10, 1, 0, 0, 0, 0),
        (names[loser], 2, 0, 1, 0, 0, 0),
    ]


def test_a_champion_without_a_fight_adds_the_without_fight_points_and_is_not_a_gold(
    client, tournament, category, new_club, enroll, generate_bracket
):
    enroll(new_club("Club Solo"), category["id"])
    generate_bracket(client, category)

    assert _ranking(client, tournament["id"]) == [("Club Solo", 1, 0, 0, 0, 1, 0)]


def test_each_festival_registration_adds_the_festival_points_to_the_club_of_the_child(
    client, tournament, category, festival_category, new_club, enroll, generate_bracket
):
    club = new_club("Club Chicos")
    for _ in range(3):
        enroll(club, festival_category(tournament["id"])["id"], birth_date="2018-01-01")
    generate_bracket(client, category)

    assert _ranking(client, tournament["id"]) == [("Club Chicos", 21, 0, 0, 0, 0, 3)]


def test_clubs_are_ordered_by_points_then_medals_then_name(
    client, draft_tournament, set_tournament_status, find_category, festival_category, new_club, enroll, play_final
):
    # Sin plata, el club que gana el oro y la plata suma 7: empata con los de un niño de Festival (7 cada uno).
    tournament_id = draft_tournament["id"]
    assert client.patch(f"/api/v1/tournaments/{tournament_id}", json={"points_silver": 0}).status_code == 200
    set_tournament_status(client, tournament_id, "registration_open")
    festival_id = festival_category(tournament_id)["id"]
    category = find_category(tournament_id, "male", "Cadete", "37.1–41 kg")
    for name, children in (("Zeta", 1), ("Beta", 2), ("Alfa", 1)):
        club = new_club(name)
        for _ in range(children):
            enroll(club, festival_id, birth_date="2018-01-01")
    medalist = new_club("Zorro")
    enroll(medalist, category["id"])
    enroll(medalist, category["id"])
    set_tournament_status(client, tournament_id, "in_progress")

    play_final(category)

    assert _ranking(client, tournament_id) == [
        ("Beta", 14, 0, 0, 0, 0, 2),
        ("Zorro", 7, 1, 1, 0, 0, 0),
        ("Alfa", 7, 0, 0, 0, 0, 1),
        ("Zeta", 7, 0, 0, 0, 0, 1),
    ]


def test_points_cannot_be_changed_outside_draft(client, tournament):
    resp = client.patch(f"/api/v1/tournaments/{tournament['id']}", json={"points_gold": 9})

    assert resp.status_code == 409
    assert resp.json()["detail"] == "Los puntos del ranking solo se cambian con el torneo en preparación"


def test_points_are_validated(client, draft_tournament):
    url = f"/api/v1/tournaments/{draft_tournament['id']}"

    assert client.patch(url, json={"points_gold": None}).status_code == 422
    assert client.patch(url, json={"points_gold": -1}).status_code == 422
    assert client.patch(url, json={"points_gold": 1001}).status_code == 422


def test_the_ranking_is_not_available_before_the_tournament_starts(client, tournament):
    resp = client.get(f"/api/v1/tournaments/{tournament['id']}/ranking")

    assert resp.status_code == 409
    assert resp.json()["detail"] == "Los resultados se conocen desde que empieza el torneo"


def test_the_ranking_of_a_draft_tournament_is_not_found_without_token(anon_client, draft_tournament):
    assert anon_client.get(f"/api/v1/tournaments/{draft_tournament['id']}/ranking").status_code == 404


def test_anyone_can_read_the_ranking_of_a_tournament_in_progress(anon_client, client, tournament, set_tournament_status):
    set_tournament_status(client, tournament["id"], "in_progress")

    resp = anon_client.get(f"/api/v1/tournaments/{tournament['id']}/ranking")

    assert resp.status_code == 200
    assert resp.json() == []
