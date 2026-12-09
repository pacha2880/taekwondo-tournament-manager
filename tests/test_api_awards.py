"""Premiación y datos del acta de la 0.12.0: un test por fila de las tablas «Premiación» y «Datos para el acta»."""

import pytest

from app.models import Registration, WeighInStatus
from tests.queue_scene import create_exhibition, enroll_field

AWARD_KEYS = {
    "registration_id",
    "athlete_id",
    "athlete_name",
    "club_name",
    "category_id",
    "category_name",
    "place_min",
    "place_max",
    "award_delivered",
    "award_delivered_at",
    "award_delivered_by",
}


@pytest.fixture()
def start_with(client, club, category, tournament, register_n_athletes, set_tournament_status, generate_bracket, db_session):
    """Inscribe `n` atletas, descalifica a los de los índices dados e inicia el torneo (sortea la llave).
    Devuelve las inscripciones, en el orden en que se inscribieron."""

    def _start(n, disqualified=()):
        registrations = register_n_athletes(client, club, category, n)
        set_tournament_status(client, tournament["id"], "weigh_in")
        for index in disqualified:
            db_session.get(Registration, registrations[index]["id"]).weigh_in_status = WeighInStatus.DISQUALIFIED
        db_session.commit()
        generate_bracket(client, category)
        return registrations

    return _start


@pytest.fixture()
def matches(client, category):
    return lambda: client.get(f"/api/v1/categories/{category['id']}/bracket").json()["matches"]


@pytest.fixture()
def play_round(matches, client, score_rounds):
    """Juega los combates listos de una ronda; en cada uno gana el lado rojo."""

    def _play_round(round_number):
        for match in matches():
            ready = match["athlete_red_id"] and match["athlete_blue_id"] and match["status"] == "pending"
            if match["round_number"] == round_number and ready:
                assert score_rounds(client, match["id"], (10, 0), (10, 0))[-1].status_code == 201

    return _play_round


@pytest.fixture()
def awards(client, tournament):
    def _awards():
        resp = client.get(f"/api/v1/tournaments/{tournament['id']}/awards")
        assert resp.status_code == 200, resp.json()
        return resp.json()

    return _awards


@pytest.fixture()
def places(awards, category):
    """{athlete_id: (place_min, place_max)} de la categoría."""
    return lambda: {a["athlete_id"]: (a["place_min"], a["place_max"]) for a in awards() if a["category_id"] == category["id"]}


def podium_of(client, tournament, category):
    podiums = client.get(f"/api/v1/tournaments/{tournament['id']}/podiums").json()
    return next(p for p in podiums if p["category_id"] == category["id"])


def lost_in_round(matches, round_number):
    """Los atletas que perdieron peleando un combate de esa ronda."""
    return [
        next(a for a in (m["athlete_red_id"], m["athlete_blue_id"]) if a != m["winner_id"])
        for m in matches
        if m["round_number"] == round_number and m["status"] == "finished"
    ]


def test_caso_1_awards_list_has_one_row_per_registration_without_private_data(
    start_with, awards, category, play_round
):
    registrations = start_with(4)
    play_round(1)

    rows = awards()

    assert {r["registration_id"] for r in rows} == {r["id"] for r in registrations} and len(rows) == 4
    assert all(r.keys() == AWARD_KEYS for r in rows)
    assert all(r["club_name"] == "Dojang Central" for r in rows)
    assert all((r["category_id"], r["category_name"]) == (category["id"], category["name"]) for r in rows)
    # Por lugar: los que ya tienen lugar, de menor a mayor; los que siguen compitiendo, al final.
    mins = [r["place_min"] for r in rows]
    assert mins == sorted(mins, key=lambda p: (p is None, p or 0))


def test_caso_1_awards_are_listed_by_category_in_the_order_of_the_categories(
    client, tournament, find_category, set_tournament_status, awards
):
    categories = enroll_field(client, find_category, tournament["id"], {"C": 1, "A": 1})
    set_tournament_status(client, tournament["id"], "in_progress")

    listed = client.get("/api/v1/categories", params={"tournament_id": tournament["id"]}).json()

    assert [r["category_id"] for r in awards()] == [c["id"] for c in listed if c["id"] in {x["id"] for x in categories.values()}]


def test_caso_2_who_is_still_competing_has_no_place(start_with, places):
    registrations = start_with(4)

    assert places() == {r["athlete_id"]: (None, None) for r in registrations}


@pytest.mark.parametrize("size, expected", [(8, (5, 8)), (16, (9, 16))])
def test_caso_3_who_lost_before_the_semifinals_gets_a_range_by_round(start_with, places, play_round, matches, size, expected):
    start_with(size)
    play_round(1)

    losers = lost_in_round(matches(), 1)

    assert len(losers) == size // 2
    assert [places()[a] for a in losers] == [expected] * len(losers)


def test_caso_3_in_a_bracket_of_16_who_lost_in_round_2_is_5_to_8(start_with, places, play_round, matches):
    start_with(16)
    play_round(1)
    play_round(2)

    losers = lost_in_round(matches(), 2)

    assert [places()[a] for a in losers] == [(5, 8)] * 4


def test_caso_4_a_semifinal_loser_is_3_to_4_until_the_final_is_decided(start_with, places, play_round, matches):
    start_with(4)
    play_round(1)

    losers = lost_in_round(matches(), 1)

    assert [places()[a] for a in losers] == [(3, 4)] * 2


def test_caso_4_once_the_final_is_decided_the_podium_bronze_is_3_and_the_other_is_4(
    client, tournament, category, start_with, places, play_round, matches
):
    start_with(4)
    play_round(1)
    play_round(2)
    podium = podium_of(client, tournament, category)
    bronze = podium["bronze"]["id"]
    other = next(a for a in lost_in_round(matches(), 1) if a != bronze)

    assert (places()[bronze], places()[other]) == ((3, 3), (4, 4))


def test_caso_5_gold_and_silver_are_1_and_2_from_the_podium(client, tournament, category, start_with, places, play_round):
    start_with(8)
    for round_number in (1, 2, 3):
        play_round(round_number)
    podium = podium_of(client, tournament, category)

    found = places()

    assert (found[podium["gold"]["id"]], found[podium["silver"]["id"]], found[podium["bronze"]["id"]]) == ((1, 1), (2, 2), (3, 3))
    assert sorted(found.values()) == [(1, 1), (2, 2), (3, 3), (4, 4), (5, 8), (5, 8), (5, 8), (5, 8)]


def test_caso_5_reading_the_awards_does_not_change_the_podium_or_the_ranking(client, tournament, category, start_with, play_round):
    start_with(4)
    play_round(1)
    play_round(2)
    podium_and_ranking = lambda: [client.get(f"/api/v1/tournaments/{tournament['id']}/{p}").json() for p in ("podiums", "ranking")]
    before = podium_and_ranking()

    assert client.get(f"/api/v1/tournaments/{tournament['id']}/awards").status_code == 200

    assert podium_and_ranking() == before
    assert podium_of(client, tournament, category)["bronze"] is not None


def test_caso_5_with_a_withdrawal_in_a_semifinal_places_1_to_3_are_the_podium(
    client, tournament, category, start_with, places, play_round, matches
):
    start_with(6)
    play_round(1)
    semifinals = [m for m in matches() if m["round_number"] == 2]
    assert client.post(f"/api/v1/matches/{semifinals[0]['id']}/forfeit", json={"athlete_id": semifinals[0]["athlete_blue_id"]}).status_code == 200
    play_round(2)
    play_round(3)
    podium = podium_of(client, tournament, category)

    found = places()

    assert [found[podium[kind]["id"]] for kind in ("gold", "silver", "bronze")] == [(1, 1), (2, 2), (3, 3)]
    assert sorted(p for p in found.values() if p is not None and p[0] <= 3) == [(1, 1), (2, 2), (3, 3)]


def test_caso_6_the_only_registrant_without_a_bracket_is_first_from_the_start(start_with, places):
    [registration] = start_with(1)

    assert places() == {registration["athlete_id"]: (1, 1)}


def test_caso_7_who_did_not_show_up_gets_the_place_of_the_round_where_they_were_eliminated(client, start_with, places, matches):
    start_with(8)
    first_round = next(m for m in matches() if m["round_number"] == 1)
    absent = first_round["athlete_blue_id"]

    assert client.post(f"/api/v1/matches/{first_round['id']}/forfeit", json={"athlete_id": absent}).status_code == 200

    assert places()[absent] == (5, 8)
    assert places()[first_round["athlete_red_id"]] == (None, None)


def test_caso_8_a_weigh_in_disqualified_has_no_place_and_no_delivery(client, start_with, places, play_round):
    registrations = start_with(4, disqualified=[0])
    play_round(1)
    disqualified = registrations[0]

    assert places()[disqualified["athlete_id"]] == (None, None)
    assert client.put(f"/api/v1/registrations/{disqualified['id']}/award").status_code == 409


def test_caso_9_festival_has_no_place_but_every_child_can_receive_their_award(client, club, tournament, set_tournament_status, awards):
    kid = client.post(
        "/api/v1/athletes",
        json={"name": "Nino", "ci": "9000001", "birth_date": "2018-01-01", "gender": "male", "grade": "kup_6", "weight_kg": 20, "club_id": club["id"]},
    ).json()
    categories = client.get("/api/v1/categories", params={"tournament_id": tournament["id"]}).json()
    festival = next(c for c in categories if c["is_festival"] and c["gender"] == "male")
    registration = client.post("/api/v1/registrations", json={"athlete_id": kid["id"], "category_id": festival["id"]}).json()
    set_tournament_status(client, tournament["id"], "in_progress")

    [row] = awards()

    assert (row["place_min"], row["place_max"], row["award_delivered"]) == (None, None, False)
    assert client.put(f"/api/v1/registrations/{registration['id']}/award").status_code == 200
    assert awards()[0]["award_delivered"] is True


def test_caso_10_exhibition_brackets_do_not_appear(client, tournament, find_category, set_tournament_status, awards):
    categories = enroll_field(client, find_category, tournament["id"], {"A": 1, "B": 1})
    set_tournament_status(client, tournament["id"], "in_progress")
    champions = [c["id"] for c in client.get(f"/api/v1/tournaments/{tournament['id']}/exhibition-candidates").json()]
    create_exhibition(client, tournament["id"], champions)

    assert sorted(r["category_id"] for r in awards()) == sorted(c["id"] for c in categories.values())


def test_caso_11_marking_a_delivery_records_when_and_who_and_repeating_changes_nothing(client, start_with, play_round, awards, clock):
    start_with(4)
    play_round(1)
    [loser, _] = [r for r in awards() if r["place_min"] == 3]
    url = f"/api/v1/registrations/{loser['registration_id']}/award"

    first = client.put(url)
    clock.advance(minutes=5)
    again = client.put(url)

    assert (first.status_code, again.status_code) == (200, 200)
    assert first.json() == again.json()
    assert first.json().keys() == AWARD_KEYS
    assert (first.json()["award_delivered"], first.json()["award_delivered_by"]) == (True, "admin")
    assert first.json()["award_delivered_at"] == "2025-11-01T12:00:00Z"


def test_caso_12_marking_who_is_still_competing_is_409_and_a_missing_registration_404(client, start_with):
    [registration, *_] = start_with(4)

    assert client.put(f"/api/v1/registrations/{registration['id']}/award").status_code == 409
    assert client.put("/api/v1/registrations/99999/award").status_code == 404
    assert client.delete("/api/v1/registrations/99999/award").status_code == 404


def test_caso_12_before_the_tournament_starts_everything_is_409(client, tournament, register_n_athletes, club, category):
    [registration] = register_n_athletes(client, club, category, 1)

    assert client.get(f"/api/v1/tournaments/{tournament['id']}/awards").status_code == 409
    assert client.put(f"/api/v1/registrations/{registration['id']}/award").status_code == 409
    assert client.delete(f"/api/v1/registrations/{registration['id']}/award").status_code == 409
    assert client.get("/api/v1/tournaments/99999/awards").status_code == 404


def test_caso_13_unmarking_a_delivery_clears_it(client, start_with, awards):
    [registration] = start_with(1)
    url = f"/api/v1/registrations/{registration['id']}/award"
    assert client.put(url).status_code == 200

    resp = client.delete(url)

    assert resp.status_code == 200
    assert [resp.json()[k] for k in ("award_delivered", "award_delivered_at", "award_delivered_by")] == [False, None, None]
    assert awards()[0]["award_delivered"] is False


def test_caso_14_what_is_delivered_is_not_stored(start_with, awards):
    start_with(1)

    assert not {k for k in awards()[0] if "medal" in k or "certificate" in k}


def test_the_awards_endpoints_need_a_token(anon_client, tournament):
    assert anon_client.get(f"/api/v1/tournaments/{tournament['id']}/awards").status_code == 401
    assert anon_client.put("/api/v1/registrations/1/award").status_code == 401
    assert anon_client.delete("/api/v1/registrations/1/award").status_code == 401
    assert anon_client.get("/api/v1/categories/1/scoresheet").status_code == 401


# --- Datos para el acta ---------------------------------------------------------------------------------------------


def scoresheet_of(client, category):
    resp = client.get(f"/api/v1/categories/{category['id']}/scoresheet")
    assert resp.status_code == 200, resp.json()
    return resp.json()


def all_keys(value):
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in all_keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in all_keys(v)}
    return set()


def test_acta_caso_1_a_category_with_a_bracket_has_tournament_matches_and_places(client, tournament, category, start_with, play_round):
    start_with(4)
    play_round(1)
    play_round(2)

    sheet = scoresheet_of(client, category)

    assert sheet["tournament_name"] == tournament["name"]
    assert (sheet["tournament_date"], sheet["tournament_location"]) == (tournament["date"], tournament["location"])
    assert (sheet["category_id"], sheet["category_name"]) == (category["id"], category["name"])
    assert sheet["area_name"] is not None
    assert [(m["round_number"], m["slot"]) for m in sheet["matches"]] == [(1, 0), (1, 1), (2, 0)]
    final = sheet["matches"][-1]
    assert final["status"] == "finished" and final["finished_at"] is not None
    assert [(r["red_points"], r["blue_points"]) for r in final["round_scores"]] == [(10, 0), (10, 0)]
    assert {"win_method", "forfeited_athlete_id", "winner_name"} <= final.keys()
    assert final["athlete_red_club_name"] == final["athlete_blue_club_name"] == "Dojang Central"
    assert sorted(p["place_min"] for p in sheet["places"]) == [1, 2, 3, 4]


def test_acta_caso_2_a_category_without_a_bracket_lists_the_registrants_and_their_places(client, category, start_with):
    [registration] = start_with(1)

    sheet = scoresheet_of(client, category)

    assert sheet["matches"] == []
    assert [(p["athlete_id"], p["place_min"]) for p in sheet["places"]] == [(registration["athlete_id"], 1)]


def test_acta_caso_3_never_shows_ci_birth_date_or_weight(client, category, start_with, play_round):
    start_with(4)
    play_round(1)
    response = client.get(f"/api/v1/categories/{category['id']}/scoresheet")
    assert response.status_code == 200

    assert not {"ci", "birth_date", "weight_kg", "first_weight_kg", "second_weight_kg"} & all_keys(response.json())
    assert "70000" not in response.text and "2012-01-01" not in response.text


def test_acta_caso_4_a_tournament_that_has_not_started_is_409_and_a_missing_category_404(client, category):
    assert client.get(f"/api/v1/categories/{category['id']}/scoresheet").status_code == 409
    assert client.get("/api/v1/categories/99999/scoresheet").status_code == 404


def test_acta_caso_5_exhibition_matches_are_not_in_any_scoresheet(client, tournament, find_category, set_tournament_status):
    categories = enroll_field(client, find_category, tournament["id"], {"A": 1, "B": 1})
    set_tournament_status(client, tournament["id"], "in_progress")
    champions = [c["id"] for c in client.get(f"/api/v1/tournaments/{tournament['id']}/exhibition-candidates").json()]
    create_exhibition(client, tournament["id"], champions)

    assert all(scoresheet_of(client, c)["matches"] == [] for c in categories.values())
