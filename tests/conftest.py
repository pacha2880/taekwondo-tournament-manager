import os
from datetime import datetime, timedelta, timezone

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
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
def _watcher_off(monkeypatch):
    """El vigilante de correos de cierre no corre solo en los tests: se llama `run_once` a mano, con el fixture `clock`."""
    monkeypatch.setenv("CLOSING_EMAILS_WATCHER", "off")


@pytest.fixture(autouse=True)
def _cheap_password_hashing(monkeypatch):
    """Argon2 con los parámetros por defecto tarda cientos de ms por contraseña: los tests usan el mínimo."""
    monkeypatch.setattr(team, "_hasher", PasswordHasher(time_cost=1, memory_cost=8, parallelism=1))


def database_is_sqlite() -> bool:
    return os.environ.get("DATABASE_URL", "sqlite:///:memory:").startswith("sqlite")


def open_test_database():
    """Base de tests vacía (SQLite en memoria, o DATABASE_URL) servida por la app. Devuelve (engine, sessionmaker)."""
    database_url = os.environ.get("DATABASE_URL", "sqlite:///:memory:")
    is_sqlite = database_is_sqlite()

    if is_sqlite:
        engine = create_engine(
            database_url, connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
    else:
        engine = create_engine(database_url)

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    if not is_sqlite:
        # Postgres es un servidor persistente, no una base nueva por test como :memory: --
        # hay que limpiarla a mano para mantener el mismo aislamiento entre tests.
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


class FakeClock:
    """Hora quieta: solo cambia con `advance` o `set`.

    No sigue la hora real porque el reloj de WSL a veces retrocede al resincronizarse, y entonces un torneo recién
    pasado a Pesaje (fecha límite = ahora) volvía a parecer abierto.
    """

    def __init__(self, start):
        self.now = start

    def utc_now(self):
        return self.now

    def advance(self, **delta):
        self.now += timedelta(**delta)

    def set(self, moment):
        self.now = moment


# Los tests corren con la hora de la app fija en esta fecha: así la fecha límite de 1 año del fixture `tournament`
# cae antes de su fecha (2026-11-15) sin importar cuándo se corra la suite.
TEST_NOW = datetime(2025, 11, 1, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    fake = FakeClock(TEST_NOW)
    monkeypatch.setattr(app_clock, "utc_now", fake.utc_now)
    return fake


@pytest.fixture()
def draft_tournament(client):
    resp = client.post(
        "/api/v1/tournaments",
        json={"name": "Copa Nacional", "date": "2026-11-15", "location": "San Salvador"},
    )
    return resp.json()


@pytest.fixture()
def tournament(client, draft_tournament, set_tournament_status):
    """Torneo con las inscripciones abiertas (fecha límite a 1 año): el caso de casi todos los tests."""
    set_tournament_status(client, draft_tournament["id"], "registration_open")
    return client.get(f"/api/v1/tournaments/{draft_tournament['id']}").json()


@pytest.fixture()
def find_category(client, db_session):
    """La categoría generada por la estructura del torneo, como la devuelve la API."""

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
    """La categoría generada que le corresponde al fixture `athlete` (14 años, kup_6, 40,5 kg)."""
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
    """Pesa con su peso declarado a las inscripciones sin pesar: `start` deja `no_show` (descalificado) al que no se pesó."""
    registrations = client.get("/api/v1/registrations", params={"tournament_id": tournament_id}).json()
    for registration in registrations:
        if registration["weigh_in_status"] == "pending":
            url = f"/api/v1/registrations/{registration['id']}/weigh-in"
            assert client.post(url, json={"weight_kg": registration["athlete"]["weight_kg"]}).status_code == 200


@pytest.fixture()
def set_tournament_status():
    """Lleva el torneo al estado pedido. Al iniciar pesa a todos (`weigh_everyone=False` para no pesar a nadie)."""

    def _set(client, tournament_id, status, weigh_everyone=True):
        url = f"/api/v1/tournaments/{tournament_id}"
        stages = ["draft", "registration_open", "weigh_in", "in_progress", "finished"]
        actions = ["open-registration", "close-registration", "start", "finish"]
        pending = actions[stages.index(client.get(url).json()["status"]) : stages.index(status)]
        if "open-registration" in pending:
            deadline = (app_clock.utc_now() + timedelta(days=365)).isoformat()
            assert client.patch(url, json={"registration_deadline": deadline}).status_code == 200
        for action in pending:
            if action == "start" and weigh_everyone:
                weigh_pending_registrations(client, tournament_id)
            resp = client.post(f"{url}/{action}")
            assert resp.status_code == 200, resp.json()

    return _set


@pytest.fixture()
def generate_bracket():
    """Lleva el torneo a `in_progress` (ahí se sortean las llaves) y devuelve el GET de la llave de la categoría."""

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
    """Carga rounds seguidos en un combate, numerados desde 1; cada uno es (puntos rojo, puntos azul)."""

    def _score(client, match_id, *scores):
        return [
            client.post(
                f"/api/v1/matches/{match_id}/rounds",
                json={"round_number": n, "red_points": red, "blue_points": blue},
            )
            for n, (red, blue) in enumerate(scores, start=1)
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
    """Inscribe `n` atletas, inicia el torneo y devuelve las rondas de la llave: `rounds[0]` es la primera."""

    def _start(n):
        register_n_athletes(client, club, category, n)
        matches = generate_bracket(client, category).json()["matches"]
        return [[m for m in matches if m["round_number"] == r] for r in range(1, max(m["round_number"] for m in matches) + 1)]

    return _start


@pytest.fixture()
def firebase(monkeypatch, _test_db):
    """Doble de Firebase: la app verifica con su clave y el id de su proyecto, sin salir a internet."""
    from app.services.firebase_auth import get_signing_key
    from tests.firebase_double import FirebaseDouble

    double = FirebaseDouble()
    monkeypatch.setenv("FIREBASE_PROJECT_ID", double.project_id)
    app.dependency_overrides[get_signing_key] = lambda: double.signing_key
    return double


@pytest.fixture()
def account_headers(firebase):
    """`account_headers("uid-2", name="Ana")` → el header `Authorization` de una cuenta con un ID token válido."""

    def _headers(uid="uid-1", **claims):
        return {"Authorization": f"Bearer {firebase.id_token(uid=uid, **claims)}"}

    return _headers
