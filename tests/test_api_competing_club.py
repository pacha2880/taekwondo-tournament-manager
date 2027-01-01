from datetime import timedelta

import pytest
from alembic import command
from sqlalchemy import create_engine, text

from tests.account_scene import *  # noqa: F403
from tests.account_scene import ACCOUNT, create_my_athlete
from tests.conftest import alembic_config_without_ini_so_env_py_keeps_the_suite_logging
from tests.queue_scene import create_exhibition

API = "/api/v1"


@pytest.fixture()
def other_club(client):
    return client.post(f"{API}/clubs", json={"name": "Club Nuevo"}).json()


@pytest.fixture()
def another_tournament(client, set_tournament_status):
    def _create(status):
        created = client.post(f"{API}/tournaments", json={"name": "Otra copa", "date": "2026-11-15", "location": "El Alto"}).json()
        set_tournament_status(client, created["id"], "registration_open")
        return created["id"], lambda: set_tournament_status(client, created["id"], status)

    return _create


@pytest.fixture()
def registrants(client):
    return lambda category_id: {row["athlete_id"]: row["club"] for row in client.get(f"{API}/categories/{category_id}/registrants").json()}


def _register(client, athlete_id, category_id):
    resp = client.post(f"{API}/registrations", json={"athlete_id": athlete_id, "category_id": category_id})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _move_as_admin(client, athlete_id, club):
    resp = client.patch(f"{API}/athletes/{athlete_id}", json={"club_id": club["id"]})
    assert (resp.status_code, resp.json()["club"]["name"]) == (200, club["name"])


def _move_as_family(anon_client, headers, athlete_id, club):
    resp = anon_client.patch(f"{ACCOUNT}/athletes/{athlete_id}", headers=headers, json={"club_id": club["id"]})
    assert (resp.status_code, resp.json()["club"]["name"]) == (200, club["name"])


@pytest.mark.parametrize(
    ("status", "after_the_family", "after_the_admin"),
    [
        ("registration_open", "Club Nuevo", "Club Nuevo"),
        ("weigh_in", "Dojang Central", "Club Nuevo"),
        ("in_progress", "Dojang Central", "Club Nuevo"),
        ("finished", "Dojang Central", "Dojang Central"),
    ],
)
def test_the_registration_follows_the_new_club_depending_on_who_changes_it_and_when(
    client, anon_client, ana, club, other_club, category, tournament, set_tournament_status, registrants, status, after_the_family, after_the_admin
):
    by_family = create_my_athlete(anon_client, ana, club)["id"]
    by_admin = create_my_athlete(anon_client, ana, club, ci="4455668", name="Otro")["id"]
    for athlete_id in (by_family, by_admin):
        _register(client, athlete_id, category["id"])
    if status == "finished":
        set_tournament_status(client, tournament["id"], "in_progress")
        [match] = client.get(f"{API}/categories/{category['id']}/bracket").json()["matches"]
        assert client.post(f"{API}/matches/{match['id']}/forfeit", json={"athlete_id": match["athlete_red_id"]}).status_code == 200
    set_tournament_status(client, tournament["id"], status)

    _move_as_family(anon_client, ana, by_family, other_club)
    _move_as_admin(client, by_admin, other_club)

    assert registrants(category["id"]) == {by_family: after_the_family, by_admin: after_the_admin}


def test_from_the_exact_deadline_the_family_no_longer_changes_it(client, anon_client, ana, club, other_club, category, tournament, registrants, clock):
    athlete_id = create_my_athlete(anon_client, ana, club)["id"]
    _register(client, athlete_id, category["id"])
    deadline = clock.utc_now().replace(microsecond=0) + timedelta(hours=1)
    assert client.patch(f"{API}/tournaments/{tournament['id']}", json={"registration_deadline": deadline.isoformat()}).status_code == 200

    clock.set(deadline - timedelta(seconds=1))
    _move_as_family(anon_client, ana, athlete_id, other_club)
    assert registrants(category["id"]) == {athlete_id: "Club Nuevo"}

    clock.set(deadline)
    _move_as_family(anon_client, ana, athlete_id, club)
    assert registrants(category["id"]) == {athlete_id: "Club Nuevo"}


def test_each_tournament_keeps_its_own_club(client, anon_client, ana, club, other_club, category, find_category, another_tournament, registrants):
    athlete_id = create_my_athlete(anon_client, ana, club)["id"]
    other_id, close_other = another_tournament("weigh_in")
    other_category = find_category(other_id, "male", "Cadete", "37.1–41 kg")
    _register(client, athlete_id, category["id"])
    _register(client, athlete_id, other_category["id"])
    close_other()

    _move_as_family(anon_client, ana, athlete_id, other_club)

    assert registrants(category["id"]) == {athlete_id: "Club Nuevo"}
    assert registrants(other_category["id"]) == {athlete_id: "Dojang Central"}


def test_a_second_registration_takes_the_club_of_the_first_one_in_that_tournament(
    client, anon_client, ana, club, other_club, category, tournament, set_tournament_status, registrants
):
    athlete_id = create_my_athlete(anon_client, ana, club)["id"]
    _register(client, athlete_id, category["id"])
    categories = client.get(f"{API}/athletes/{athlete_id}/eligible-categories", params={"tournament_id": tournament["id"]}).json()
    poomsae_id = next(c["id"] for c in categories if c["discipline"] == "poomsae")
    set_tournament_status(client, tournament["id"], "weigh_in")
    _move_as_family(anon_client, ana, athlete_id, other_club)

    registration = _register(client, athlete_id, poomsae_id)

    assert registration["athlete"]["club"]["name"] == "Club Nuevo"
    assert registrants(poomsae_id) == registrants(category["id"]) == {athlete_id: "Dojang Central"}
    _move_as_admin(client, athlete_id, club)
    _move_as_admin(client, athlete_id, other_club)
    assert registrants(poomsae_id) == registrants(category["id"]) == {athlete_id: "Club Nuevo"}


def _what_the_tournament_shows(client, tournament_id, category_id, clubs, areas):
    get = lambda path: client.get(f"{API}{path}").json()  # noqa: E731
    return {
        "podiums": get(f"/tournaments/{tournament_id}/podiums"),
        "ranking": get(f"/tournaments/{tournament_id}/ranking"),
        "awards": get(f"/tournaments/{tournament_id}/awards"),
        "scoresheet": get(f"/categories/{category_id}/scoresheet"),
        "queues": [get(f"/areas/{area['id']}/queue") for area in areas],
        "club_matches": [[match["id"] for match in get(f"/tournaments/{tournament_id}/clubs/{club['id']}/matches")] for club in clubs],
    }


def test_a_finished_tournament_shows_the_same_after_the_club_changes_and_one_in_progress_does_not(
    client, club, other_club, category, tournament, register_n_athletes, generate_bracket, score_rounds, set_tournament_status
):
    winner = register_n_athletes(client, club, category, 2)[0]["athlete_id"]
    [match] = generate_bracket(client, category).json()["matches"]
    points = (10, 0) if match["athlete_red_id"] == winner else (0, 10)
    score_rounds(client, match["id"], points, points)
    areas = client.get(f"{API}/tournaments/{tournament['id']}/areas").json()
    look = lambda: _what_the_tournament_shows(client, tournament["id"], category["id"], [club, other_club], areas)  # noqa: E731
    before = look()
    assert [row["club_name"] for row in before["ranking"]] == ["Dojang Central"]

    _move_as_admin(client, winner, other_club)
    in_progress = look()
    assert [(row["club_name"], row["gold"]) for row in in_progress["ranking"]] == [("Club Nuevo", 1), ("Dojang Central", 0)]
    assert in_progress["podiums"][[row["category_id"] for row in before["podiums"]].index(category["id"])]["gold"]["club_name"] == "Club Nuevo"
    assert before["club_matches"][1] == [] and in_progress["club_matches"][1] == [match["id"]]
    assert all(before[part] != in_progress[part] for part in before)

    set_tournament_status(client, tournament["id"], "finished")
    _move_as_admin(client, winner, club)
    assert look() == in_progress


def test_an_exhibition_bracket_shows_the_club_of_the_registration(
    client, anon_client, ana, club, other_club, category, tournament, find_category, set_tournament_status
):
    alone = [category["id"], find_category(tournament["id"], "male", "Cadete", "41.1–45 kg")["id"]]
    athletes = [create_my_athlete(anon_client, ana, club, ci=f"445566{i}", name=f"Solo {i}", weight_kg=40 + 3 * i)["id"] for i in range(2)]
    for athlete_id, category_id in zip(athletes, alone):
        _register(client, athlete_id, category_id)
    set_tournament_status(client, tournament["id"], "in_progress")
    _move_as_family(anon_client, ana, athletes[0], other_club)

    candidates = client.get(f"{API}/tournaments/{tournament['id']}/exhibition-candidates").json()
    assert [row["club_name"] for row in candidates] == ["Dojang Central", "Dojang Central"]
    create_exhibition(client, tournament["id"], athletes)
    [match] = client.get(f"{API}/tournaments/{tournament['id']}/clubs/{club['id']}/matches").json()
    assert (match["athlete_red_club_name"], match["athlete_blue_club_name"]) == ("Dojang Central", "Dojang Central")
    assert client.get(f"{API}/tournaments/{tournament['id']}/clubs/{other_club['id']}/matches").json() == []


def test_the_migration_fills_the_saved_registrations_with_the_current_club_of_their_athlete(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migration.db'}"
    monkeypatch.setattr("app.database.DATABASE_URL", url)
    config = alembic_config_without_ini_so_env_py_keeps_the_suite_logging()
    command.upgrade(config, "a7c2e9d4b813")
    engine = create_engine(url)
    with engine.begin() as connection:
        for statement in (
            "INSERT INTO clubs (id, name) VALUES (7, 'Uno'), (8, 'Dos')",
            "INSERT INTO athletes (id, name, birth_date, gender, grade, weight_kg, club_id) VALUES (1, 'Ana', '2012-01-01', 'FEMALE', 'KUP_6', 40, 8), (2, 'Beto', '2012-01-01', 'MALE', 'KUP_6', 40, 7)",
            "INSERT INTO registrations (id, athlete_id, category_id, weigh_in_status) VALUES (1, 1, 1, 'PENDING'), (2, 2, 1, 'PENDING'), (3, 1, 2, 'PENDING')",
        ):
            connection.execute(text(statement))

    command.upgrade(config, "b9e4c1f7d350")

    with engine.connect() as connection:
        clubs = dict(connection.execute(text("SELECT id, club_id FROM registrations")).all())
    engine.dispose()
    assert clubs == {1: 8, 2: 7, 3: 8}
