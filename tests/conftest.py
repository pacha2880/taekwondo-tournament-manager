import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic.config import Config
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import clock as app_clock
from app.auth import create_access_token
from app.database import Base, get_db, get_session_factory
from app.main import app
from app.models import Category, Gender, GradeGroup
from app.services import team


@pytest.fixture(autouse=True)
def _long_secret_key(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "clave-de-prueba-solo-para-pytest-0123456789")


@pytest.fixture(autouse=True)
def _closing_emails_watcher_runs_only_by_hand(monkeypatch):
    monkeypatch.setenv("CLOSING_EMAILS_WATCHER", "off")


@pytest.fixture(autouse=True)
def _no_test_sends_real_alerts(monkeypatch):
    monkeypatch.delenv("ALERTS_URL", raising=False)
    monkeypatch.delenv("ALERTS_KEY", raising=False)


@pytest.fixture(autouse=True)
def _cheap_password_hashing(monkeypatch):
    monkeypatch.setattr(team, "_hasher", PasswordHasher(time_cost=1, memory_cost=8, parallelism=1))


def database_is_sqlite() -> bool:
    return os.environ.get("DATABASE_URL", "sqlite:///:memory:").startswith("sqlite")


def refuse_to_wipe_a_database_that_is_not_for_tests(database_url: str) -> None:
    name = make_url(database_url).database or ""
    if not database_is_sqlite() and not name.endswith("_test"):
        pytest.exit(f"La suite borra todas las tablas: DATABASE_URL apunta a «{name}» y tiene que terminar en _test.", returncode=2)


def alembic_config_without_ini_so_env_py_keeps_the_suite_logging() -> Config:
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parents[1] / "alembic"))
    return config


def open_test_database():
    database_url = os.environ.get("DATABASE_URL", "sqlite:///:memory:")
    refuse_to_wipe_a_database_that_is_not_for_tests(database_url)
    is_sqlite = database_is_sqlite()

    if is_sqlite:
        engine = create_engine(
            database_url, connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
    else:
        engine = create_engine(database_url)

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    database_survives_between_tests = not is_sqlite
    if database_survives_between_tests:
        Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_session_factory] = lambda: TestingSessionLocal
    return engine, TestingSessionLocal


def close_test_database(engine) -> None:
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture()
def _test_db():
    engine, TestingSessionLocal = open_test_database()
    yield TestingSessionLocal
    close_test_database(engine)


@pytest.fixture()
def db_session(_test_db):
    session = _test_db()
    yield session
    session.close()


@pytest.fixture()
def client(_test_db):
    with TestClient(app) as test_client:
        test_client.headers["Authorization"] = f"Bearer {create_access_token('admin')}"
        yield test_client


@pytest.fixture()
def anon_client(_test_db):
    with TestClient(app) as anonymous:
        yield anonymous


@pytest.fixture()
def club(client):
    resp = client.post("/api/v1/clubs", json={"name": "Dojang Central"})
    return resp.json()


class FrozenClock:
    def __init__(self, start):
        self.now = start

    def utc_now(self):
        return self.now

    def advance(self, **delta):
        self.now += timedelta(**delta)

    def set(self, moment):
        self.now = moment


TEST_NOW = datetime(2025, 11, 1, 12, 0, tzinfo=timezone.utc)
TOURNAMENT_DATE = date(2026, 11, 15)
REGISTRATION_WINDOW = timedelta(days=365)
assert (TEST_NOW + REGISTRATION_WINDOW).date() < TOURNAMENT_DATE


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    fake = FrozenClock(TEST_NOW)
    monkeypatch.setattr(app_clock, "utc_now", fake.utc_now)
    return fake


@pytest.fixture()
def draft_tournament(client):
    resp = client.post(
        "/api/v1/tournaments",
        json={"name": "Copa Nacional", "date": TOURNAMENT_DATE.isoformat(), "location": "San Salvador"},
    )
    return resp.json()


@pytest.fixture()
def tournament(client, draft_tournament, set_tournament_status):
    set_tournament_status(client, draft_tournament["id"], "registration_open")
    return client.get(f"/api/v1/tournaments/{draft_tournament['id']}").json()


@pytest.fixture()
def find_category(client, db_session):
    def _find(tournament_id, gender, age_label, weight_label, grade_group="Principiantes"):
        found = db_session.scalars(
            select(Category)
            .join(GradeGroup, Category.grade_group_id == GradeGroup.id)
            .where(
                Category.tournament_id == tournament_id,
                Category.gender == Gender(gender),
                Category.age_label == age_label,
                Category.weight_label == weight_label,
                GradeGroup.name == grade_group,
            )
        ).one()
        return client.get(f"/api/v1/categories/{found.id}").json()

    return _find


@pytest.fixture()
def category(find_category, tournament):
    return find_category(tournament["id"], "male", "Cadete", "37.1–41 kg")


@pytest.fixture()
def athlete(client, club):
    resp = client.post(
        "/api/v1/athletes",
        json={
            "name": "Juan Perez",
            "ci": "1234567",
            "birth_date": "2012-05-01",
            "gender": "male",
            "grade": "kup_6",
            "weight_kg": 40.5,
            "club_id": club["id"],
        },
    )
    return resp.json()


def weigh_pending_registrations(client, tournament_id):
    registrations = client.get("/api/v1/registrations", params={"tournament_id": tournament_id}).json()
    for registration in registrations:
        if registration["weigh_in_status"] == "pending":
            url = f"/api/v1/registrations/{registration['id']}/weigh-in"
            assert client.post(url, json={"weight_kg": registration["athlete"]["weight_kg"]}).status_code == 200


@pytest.fixture()
def set_tournament_status():
    def _set(client, tournament_id, status, weigh_everyone=True):
        url = f"/api/v1/tournaments/{tournament_id}"
        stages = ["draft", "registration_open", "weigh_in", "in_progress", "finished"]
        actions = ["open-registration", "close-registration", "start", "finish"]
        pending = actions[stages.index(client.get(url).json()["status"]) : stages.index(status)]
        if "open-registration" in pending:
            deadline = (app_clock.utc_now() + REGISTRATION_WINDOW).isoformat()
            assert client.patch(url, json={"registration_deadline": deadline}).status_code == 200
        for action in pending:
            if action == "start" and weigh_everyone:
                weigh_pending_registrations(client, tournament_id)
            resp = client.post(f"{url}/{action}")
            assert resp.status_code == 200, resp.json()

    return _set


@pytest.fixture()
def generate_bracket():
    def _generate(client, category):
        tournament_url = f"/api/v1/tournaments/{category['tournament_id']}"
        if client.get(tournament_url).json()["status"] == "registration_open":
            assert client.post(f"{tournament_url}/close-registration").status_code == 200
        if client.get(tournament_url).json()["status"] == "weigh_in":
            weigh_pending_registrations(client, category["tournament_id"])
            assert client.post(f"{tournament_url}/start").status_code == 200
        return client.get(f"/api/v1/categories/{category['id']}/bracket")

    return _generate


@pytest.fixture()
def score_rounds():
    def _score(client, match_id, *red_blue_points_per_round):
        return [
            client.post(
                f"/api/v1/matches/{match_id}/rounds",
                json={"round_number": n, "red_points": red, "blue_points": blue},
            )
            for n, (red, blue) in enumerate(red_blue_points_per_round, start=1)
        ]

    return _score


@pytest.fixture()
def register_n_athletes():
    def _register(client, club, category, n, weight_kg=40):
        registrations = []
        for i in range(n):
            athlete = client.post(
                "/api/v1/athletes",
                json={
                    "name": f"Atleta {i}",
                    "ci": str(7000000 + i),
                    "birth_date": "2012-01-01",
                    "gender": "male",
                    "grade": "kup_6",
                    "weight_kg": weight_kg,
                    "club_id": club["id"],
                },
            ).json()
            resp = client.post(
                "/api/v1/registrations",
                json={"athlete_id": athlete["id"], "category_id": category["id"]},
            )
            registrations.append(resp.json())
        return registrations

    return _register


@pytest.fixture()
def started_bracket(client, club, category, register_n_athletes, generate_bracket):
    def _start(n):
        register_n_athletes(client, club, category, n)
        matches = generate_bracket(client, category).json()["matches"]
        return [[m for m in matches if m["round_number"] == r] for r in range(1, max(m["round_number"] for m in matches) + 1)]

    return _start


@pytest.fixture()
def firebase(monkeypatch, _test_db):
    from app.services.firebase_auth import get_signing_key
    from tests.firebase_double import FirebaseDouble

    double = FirebaseDouble()
    monkeypatch.setenv("FIREBASE_PROJECT_ID", double.project_id)
    app.dependency_overrides[get_signing_key] = lambda: double.signing_key
    return double


@pytest.fixture()
def account_headers(firebase):
    def _headers(uid="uid-1", **claims):
        return {"Authorization": f"Bearer {firebase.id_token(uid=uid, **claims)}"}

    return _headers


@pytest.fixture
def check_runs_before_the_rival_commits(monkeypatch):
    def first_call_finds_it_free(module, check_name: str) -> None:
        real_check = getattr(module, check_name)
        calls = []

        def check(*args, **kwargs):
            calls.append(args)
            if len(calls) > 1:
                real_check(*args, **kwargs)

        monkeypatch.setattr(module, check_name, check)

    return first_call_finds_it_free
