"""Modo caos, requests simultáneos: el mismo request disparado varias veces a la vez (doble clic, reintento con mala
señal). Solo contra Postgres (`taekwondo_test`): SQLite en memoria comparte una sola conexión y no tiene carreras.

    DATABASE_URL=postgresql+psycopg://taekwondo:taekwondo@localhost:5432/taekwondo_test .venv/bin/pytest -m chaos -q

Lo esperado: ningún 5xx, exactamente un 2xx y el resto 4xx, y la base consistente.
"""

import threading

import pytest

from app.models import Registration
from tests.chaos.invariants import find_violations
from tests.conftest import database_is_sqlite, weigh_pending_registrations

pytestmark = [
    pytest.mark.chaos,
    pytest.mark.skipif(database_is_sqlite(), reason="las carreras solo se ven con Postgres (DATABASE_URL)"),
]

COPIES = 8


def burst(client, method, url, **kwargs) -> list:
    """Dispara `COPIES` veces el mismo request a la vez y devuelve los códigos (o la excepción) de cada uno."""
    return burst_mixed(client, [(method, url, kwargs)] * COPIES)


def burst_mixed(client, requests) -> list:
    """Dispara a la vez requests distintos, cada uno `(método, url, kwargs)`, y devuelve el código (o la excepción) de
    cada uno en el mismo orden."""
    barrier = threading.Barrier(len(requests))
    results = [None] * len(requests)

    def send(i):
        method, url, kwargs = requests[i]
        barrier.wait()
        try:
            results[i] = client.request(method, url, **kwargs).status_code
        except Exception as exc:  # una excepción sin manejar en la app es un 500
            results[i] = exc

    threads = [threading.Thread(target=send, args=(i,)) for i in range(len(requests))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


def assert_no_crash(results):
    crashes = [r for r in results if isinstance(r, Exception) or r >= 500]
    assert not crashes, f"5xx o excepciones: {crashes!r}"


def assert_exactly_one_success(results, success):
    assert_no_crash(results)
    assert sorted(results).count(success) == 1, f"se esperaba un solo {success}: {results}"


def assert_consistent(db_session):
    db_session.expire_all()
    violations = find_violations(db_session)
    assert not violations, "\n".join(violations)


def test_same_registration_at_once(client, db_session, athlete, category):
    results = burst(client, "POST", "/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})

    assert_exactly_one_success(results, 201)
    assert_consistent(db_session)

def test_same_poomsae_registration_at_once(client, db_session, tournament, athlete):
    poomsae = next(c for c in client.get("/api/v1/categories", params={"tournament_id": tournament["id"], "discipline": "poomsae"}).json() if c["name"] == "Poomsae · Principiantes · Cadete · Masculino")
    results = burst(client, "POST", "/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": poomsae["id"]})
    assert_exactly_one_success(results, 201)
    assert_consistent(db_session)


def test_sparring_and_poomsae_registration_at_once_both_succeed(client, db_session, tournament, athlete, category):
    poomsae = next(c for c in client.get("/api/v1/categories", params={"tournament_id": tournament["id"], "discipline": "poomsae"}).json() if c["name"] == "Poomsae · Principiantes · Cadete · Masculino")
    requests = [("POST", "/api/v1/registrations", {"json": {"athlete_id": athlete["id"], "category_id": c["id"]}}) for c in (category, poomsae)] * 4
    results = burst_mixed(client, requests)
    assert_no_crash(results)
    assert sorted(results).count(201) == 2, results
    assert_consistent(db_session)


def test_open_registration_at_once(client, draft_tournament):
    url = f"/api/v1/tournaments/{draft_tournament['id']}"
    assert client.patch(url, json={"registration_deadline": "2026-01-01T00:00:00+00:00"}).status_code == 200
    assert_exactly_one_success(burst(client, "POST", f"{url}/open-registration"), 200)


def test_close_registration_at_once(client, tournament):
    assert_exactly_one_success(burst(client, "POST", f"/api/v1/tournaments/{tournament['id']}/close-registration"), 200)


def test_same_weigh_in_at_once(client, db_session, tournament, category, club, register_n_athletes):
    registration = register_n_athletes(client, club, category, 1)[0]
    assert client.post(f"/api/v1/tournaments/{tournament['id']}/close-registration").status_code == 200
    results = burst(client, "POST", f"/api/v1/registrations/{registration['id']}/weigh-in", json={"weight_kg": 40})
    assert_exactly_one_success(results, 200)
    assert_consistent(db_session)


def test_start_at_once(client, db_session, tournament, category, club, register_n_athletes, set_tournament_status):
    register_n_athletes(client, club, category, 3)
    set_tournament_status(client, tournament["id"], "weigh_in")
    weigh_pending_registrations(client, tournament["id"])
    assert_exactly_one_success(burst(client, "POST", f"/api/v1/tournaments/{tournament['id']}/start"), 200)
    assert_consistent(db_session)


def test_same_round_at_once(client, db_session, category, club, register_n_athletes, generate_bracket):
    register_n_athletes(client, club, category, 2)
    match = generate_bracket(client, category).json()["matches"][0]
    payload = {"round_number": 1, "red_points": 5, "blue_points": 1}
    assert_exactly_one_success(burst(client, "POST", f"/api/v1/matches/{match['id']}/rounds", json=payload), 201)
    assert_consistent(db_session)


def test_finish_at_once(client, db_session, category, club, register_n_athletes, generate_bracket, score_rounds):
    register_n_athletes(client, club, category, 2)
    match = generate_bracket(client, category).json()["matches"][0]
    score_rounds(client, match["id"], (5, 1), (5, 1))
    assert_exactly_one_success(burst(client, "POST", f"/api/v1/tournaments/{category['tournament_id']}/finish"), 200)
    assert_consistent(db_session)


def test_same_forfeit_at_once(client, db_session, category, club, register_n_athletes, generate_bracket):
    register_n_athletes(client, club, category, 2)
    match = generate_bracket(client, category).json()["matches"][0]
    url = f"/api/v1/matches/{match['id']}/forfeit"
    assert_exactly_one_success(burst(client, "POST", url, json={"athlete_id": match["athlete_red_id"]}), 200)
    assert_exactly_one_success(burst(client, "DELETE", url), 200)
    assert_consistent(db_session)


def test_delete_registration_at_once(client, db_session, tournament, category, club, register_n_athletes):
    registration = register_n_athletes(client, club, category, 1)[0]
    assert_exactly_one_success(burst(client, "DELETE", f"/api/v1/registrations/{registration['id']}"), 204)
    assert_consistent(db_session)


def test_registering_while_the_date_moves_to_another_year(client, db_session, tournament, athlete, category):
    url = f"/api/v1/tournaments/{tournament['id']}"
    register = ("POST", "/api/v1/registrations", {"json": {"athlete_id": athlete["id"], "category_id": category["id"]}})
    move = ("PATCH", url, {"json": {"date": "2027-01-10"}})
    assert_no_crash(burst_mixed(client, [register, move] * 4))
    # Sea cual sea el orden, nunca queda un inscrito con la fecha en otro año (la edad ya no encajaría).
    assert_consistent(db_session)
    registered = client.get("/api/v1/registrations", params={"tournament_id": tournament["id"]}).json()
    assert not registered or client.get(url).json()["date"].startswith("2026")


def test_moving_the_deadline_while_registration_closes(client, tournament):
    url = f"/api/v1/tournaments/{tournament['id']}"
    deadline = {"json": {"registration_deadline": "2026-01-01T00:00:00+00:00"}}
    results = burst_mixed(client, [("POST", f"{url}/close-registration", {}), ("PATCH", url, deadline)] * 4)
    assert_no_crash(results)
    assert client.get(url).json()["status"] == "weigh_in"
    assert results.count(200) >= 1


def test_category_structure_while_registration_opens(client, db_session, draft_tournament):
    url = f"/api/v1/tournaments/{draft_tournament['id']}"
    assert client.patch(url, json={"registration_deadline": "2026-01-01T00:00:00+00:00"}).status_code == 200
    structure = client.get(f"{url}/category-structure").json()
    body = {
        "grade_groups": [{"id": g["id"], "name": g["name"], "from_grade": g["from_grade"]} for g in structure["grade_groups"]],
        "age_divisions": [
            {"id": d["id"], "name": d["name"], "from_age": d["from_age"], "weight_limits": d["weight_limits"]}
            for d in structure["age_divisions"][1:]
        ],
    }
    results = burst_mixed(client, [("PUT", f"{url}/category-structure", {"json": body}), ("POST", f"{url}/open-registration", {})] * 4)
    assert_no_crash(results)
    assert client.get(url).json()["status"] == "registration_open"
    assert_consistent(db_session)


def _two_champions_without_a_fight(client, club, tournament, find_category, set_tournament_status):
    athlete_ids = []
    for ci, weight, weight_label in ((7100001, 40, "37.1–41 kg"), (7100002, 43, "41.1–45 kg")):
        athlete = client.post(
            "/api/v1/athletes",
            json={"name": f"Campeon {ci}", "ci": str(ci), "birth_date": "2012-01-01", "gender": "male", "grade": "kup_6", "weight_kg": weight, "club_id": club["id"]},
        ).json()
        category = find_category(tournament["id"], "male", "Cadete", weight_label)
        assert client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]}).status_code == 201
        athlete_ids.append(athlete["id"])
    set_tournament_status(client, tournament["id"], "in_progress")
    return athlete_ids


def test_exhibition_bracket_create_and_delete_at_once(client, db_session, club, tournament, find_category, set_tournament_status):
    athlete_ids = _two_champions_without_a_fight(client, club, tournament, find_category, set_tournament_status)
    url = f"/api/v1/tournaments/{tournament['id']}/exhibition-brackets"
    assert_no_crash(burst(client, "POST", url, json={"athlete_ids": athlete_ids}))
    brackets = client.get(url).json()
    assert brackets
    for bracket in brackets[1:]:
        assert client.delete(f"/api/v1/exhibition-brackets/{bracket['id']}").status_code == 204
    assert_exactly_one_success(burst(client, "DELETE", f"/api/v1/exhibition-brackets/{brackets[0]['id']}"), 204)
    assert_consistent(db_session)


def test_same_award_delivery_at_once(client, db_session, tournament, category, club, register_n_athletes, generate_bracket, score_rounds):
    registrations = register_n_athletes(client, club, category, 4)
    matches = generate_bracket(client, category).json()["matches"]
    first = next(m for m in matches if m["round_number"] == 1)
    score_rounds(client, first["id"], (10, 0), (10, 0))
    loser = next(r for r in registrations if r["athlete_id"] == first["athlete_blue_id"])

    results = burst(client, "PUT", f"/api/v1/registrations/{loser['id']}/award")

    assert_no_crash(results)
    assert results == [200] * COPIES
    db_session.expire_all()
    registration = db_session.get(Registration, loser["id"])
    assert registration.award_delivered_at is not None and registration.award_delivered_by == "admin"


def _semifinals_with_a_corrected_winner_and_a_final(client, category, club, register_n_athletes, generate_bracket, score_rounds):
    register_n_athletes(client, club, category, 4)
    matches = generate_bracket(client, category).json()["matches"]
    semifinals = [m for m in matches if m["round_number"] == 1]
    final = next(m for m in matches if m["round_number"] == 2)
    score_rounds(client, semifinals[0]["id"], (10, 5), (10, 5))
    score_rounds(client, semifinals[1]["id"], (10, 5), (10, 5))
    return semifinals, final


def test_correcting_a_winner_while_the_next_match_gets_its_first_round(
    client, db_session, category, club, register_n_athletes, generate_bracket, score_rounds
):
    """Corregir el ganador de una semifinal a la vez que se carga el primer round de la final: o gana la corrección
    (la final sigue sin rounds) o gana el round (la corrección da 409); nunca las dos."""
    semifinals, final = _semifinals_with_a_corrected_winner_and_a_final(
        client, category, club, register_n_athletes, generate_bracket, score_rounds
    )
    correction = ("POST", f"/api/v1/matches/{semifinals[0]['id']}/corrections", {"json": {"round_scores": [{"red_points": 1, "blue_points": 9}] * 2}})
    first_round = ("POST", f"/api/v1/matches/{final['id']}/rounds", {"json": {"round_number": 1, "red_points": 5, "blue_points": 1}})

    results = burst_mixed(client, [correction, first_round] * 4)

    assert_no_crash(results)
    assert sorted(set(results) - {409}) in ([200, 201], [201], [200]), results
    corrected = client.get(f"/api/v1/matches/{semifinals[0]['id']}").json()
    final_now = client.get(f"/api/v1/matches/{final['id']}").json()
    assert final_now["athlete_red_id"] == corrected["winner_id"]
    assert_consistent(db_session)


def test_same_correction_at_once(client, db_session, category, club, register_n_athletes, generate_bracket, score_rounds):
    semifinals, _ = _semifinals_with_a_corrected_winner_and_a_final(
        client, category, club, register_n_athletes, generate_bracket, score_rounds
    )
    url = f"/api/v1/matches/{semifinals[0]['id']}/corrections"

    results = burst(client, "POST", url, json={"round_scores": [{"red_points": 1, "blue_points": 9}] * 2})

    # Cada copia reemplaza el resultado entero con el mismo cuerpo: todas entran, y la bitácora tiene una fila por copia.
    assert_no_crash(results)
    assert set(results) == {200}
    assert len(client.get(url).json()) == COPIES
    assert_consistent(db_session)


def test_category_change_at_once_with_a_weigh_in_of_the_same_athlete(client, db_session, athlete, category, find_category, tournament):
    """El admin cambia de categoría mientras la mesa pesa al mismo atleta (0.13.0): el pesaje se juzga contra la
    categoría en la que queda la inscripción, nunca contra la vieja."""
    from app.models import Athlete

    other = find_category(tournament["id"], "male", "Cadete", "41.1–45 kg")
    registration = client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]}).json()
    assert client.post(f"/api/v1/tournaments/{tournament['id']}/close-registration").status_code == 200
    db_session.get(Athlete, athlete["id"]).weight_kg = 43  # el PATCH no deja sacarlo de su categoría: se lo mueve en la base
    db_session.commit()
    base = f"/api/v1/registrations/{registration['id']}"

    results = burst_mixed(client, [("PATCH", base, {"json": {"category_id": other["id"]}}), ("POST", f"{base}/weigh-in", {"json": {"weight_kg": 43}})] * 3)

    assert_no_crash(results)
    final = client.get("/api/v1/registrations").json()[0]
    assert final["category"]["id"] == other["id"]
    assert (final["weigh_in_status"], final["first_weight_kg"]) in {("pending", None), ("cleared", 43.0)}, final
    assert_consistent(db_session)
