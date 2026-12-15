"""Modo caos, requests simultáneos: el mismo request disparado varias veces a la vez (doble clic, reintento con mala
señal). Solo contra Postgres (`taekwondo_test`): SQLite en memoria comparte una sola conexión y no tiene carreras.

    DATABASE_URL=postgresql+psycopg://taekwondo:taekwondo@localhost:5432/taekwondo_test .venv/bin/pytest -m chaos -q

Lo esperado: ningún 5xx, exactamente un 2xx y el resto 4xx, y la base consistente.
"""

import threading

import pytest

from tests.chaos.invariants import find_violations
from tests.conftest import database_is_sqlite, weigh_pending_registrations

pytestmark = [
    pytest.mark.chaos,
    pytest.mark.skipif(database_is_sqlite(), reason="las carreras solo se ven con Postgres (DATABASE_URL)"),
]

COPIES = 8


def burst(client, method, url, **kwargs) -> list:
    """Dispara `COPIES` veces el mismo request a la vez y devuelve los códigos (o la excepción) de cada uno."""
    barrier = threading.Barrier(COPIES)
    results = [None] * COPIES

    def send(i):
        barrier.wait()
        try:
            results[i] = client.request(method, url, **kwargs).status_code
        except Exception as exc:  # una excepción sin manejar en la app es un 500
            results[i] = exc

    threads = [threading.Thread(target=send, args=(i,)) for i in range(COPIES)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


def assert_exactly_one_success(results, success):
    crashes = [r for r in results if isinstance(r, Exception) or r >= 500]
    assert not crashes, f"5xx o excepciones: {crashes!r}"
    assert sorted(results).count(success) == 1, f"se esperaba un solo {success}: {results}"


def assert_consistent(db_session):
    db_session.expire_all()
    violations = find_violations(db_session)
    assert not violations, "\n".join(violations)


def test_same_registration_at_once(client, db_session, athlete, category):
    results = burst(client, "POST", "/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})
    assert_exactly_one_success(results, 201)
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
