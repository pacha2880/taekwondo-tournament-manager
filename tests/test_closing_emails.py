"""Correo al vencer la fecha límite (tabla de casos de la 0.13.0 en docs/BACKLOG.md). El número de cada caso es la fila de la tabla."""

import asyncio
import datetime
import itertools
import logging
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

import app.main
from app.models import (
    Account, Athlete, Category, Discipline, Gender, Grade, OutboxEmail, OutboxStatus, Registration, Tournament, WeighInStatus,
)
from app.services import closing_emails
from app.services.mailer import MailerError

ORGANIZER = "organizador@torneo.test"


class RecordingMailer:
    """Doble de Brevo: guarda lo que se «envía»; falla para los destinatarios de `failing_for`."""

    def __init__(self, failing_for=()):
        self.sent = []
        self.failing_for = set(failing_for)

    def send(self, to, subject, body):
        if to in self.failing_for:
            raise MailerError("Brevo respondió 503")
        self.sent.append((to, subject, body))


@pytest.fixture()
def make_account(db_session):
    counter = itertools.count(1)

    def _make(email=None, name="Instructora"):
        n = next(counter)
        account = Account(
            firebase_uid=f"uid-{n}",
            email=email or f"cuenta{n}@correo.test",
            name=name,
            created_at=datetime.datetime(2025, 10, 1),
        )
        db_session.add(account)
        db_session.commit()
        return account

    return _make


@pytest.fixture()
def enroll(client, club, category, db_session):
    """Crea un atleta (con CI, fecha de nacimiento y peso reconocibles), lo inscribe y lo vincula a su cuenta."""
    counter = itertools.count(1)

    def _enroll(account=None, registered_by=None, name=None):
        n = next(counter)
        athlete = client.post(
            "/api/v1/athletes",
            json={
                "name": name or f"Atleta Numero{n}",
                "ci": str(8000000 + n),
                "birth_date": "2012-05-01",
                "gender": "male",
                "grade": "kup_6",
                "weight_kg": 40.5,
                "club_id": club["id"],
            },
        ).json()
        resp = client.post("/api/v1/registrations", json={"athlete_id": athlete["id"], "category_id": category["id"]})
        assert resp.status_code == 201, resp.json()
        db_session.get(Athlete, athlete["id"]).account_id = account.id if account else None
        if registered_by:
            db_session.get(Registration, resp.json()["id"]).registered_by_account_id = registered_by.id
        db_session.commit()
        return athlete

    return _enroll


@pytest.fixture()
def lap(_test_db, clock):
    """Una vuelta del vigilante con la hora actual del fixture `clock`."""

    def _lap(mailer=None):
        closing_emails.run_once(_test_db, mailer, clock.utc_now())

    return _lap


@pytest.fixture()
def emails(db_session):
    def _emails():
        db_session.expire_all()
        return list(db_session.scalars(select(OutboxEmail).order_by(OutboxEmail.id)))

    return _emails


@pytest.fixture()
def queued_at(db_session, tournament):
    def _queued_at():
        db_session.expire_all()
        return db_session.get(Tournament, tournament["id"]).closing_emails_queued_at

    return _queued_at


@pytest.fixture()
def organizer(monkeypatch):
    monkeypatch.setenv("ORGANIZER_EMAIL", ORGANIZER)


@pytest.fixture()
def expire_deadline(clock):
    """Pasa la hora más allá de la fecha límite del torneo (1 año): se llama después de inscribir."""
    return lambda: clock.advance(days=366)


def test_casos_1_11_15_al_vencer_la_fecha_se_arman_los_correos_una_sola_vez_aunque_el_servicio_haya_dormido(
    make_account, enroll, lap, emails, queued_at, clock
):
    enroll(make_account())

    lap()
    assert emails() == [] and queued_at() is None  # caso 15: no hay correo por cada inscripción

    clock.advance(days=900)  # caso 11: el servicio estuvo dormido muy pasado el vencimiento; se pone al día en la vuelta
    lap()
    assert len(emails()) == 1
    assert queued_at() == clock.utc_now().replace(tzinfo=None)


def test_caso_1_close_registration_del_admin_tambien_dispara_los_correos(
    client, tournament, make_account, enroll, lap, emails
):
    enroll(make_account())
    lap()
    assert emails() == []

    assert client.post(f"/api/v1/tournaments/{tournament['id']}/close-registration").status_code == 200
    lap()

    assert len(emails()) == 1


def test_casos_1_13_un_torneo_sin_inscripciones_de_cuentas_se_marca_igual_y_uno_en_draft_no_genera_nada(
    client, enroll, organizer, lap, emails, queued_at, expire_deadline, db_session
):
    enroll(None)
    draft = client.post("/api/v1/tournaments", json={"name": "Borrador", "date": "2026-11-15", "location": "X"}).json()

    expire_deadline()
    lap()

    assert emails() == [] and queued_at() is not None
    db_session.expire_all()
    assert db_session.get(Tournament, draft["id"]).closing_emails_queued_at is None  # en draft, sin fecha límite


def test_casos_2_3_4_cada_cuenta_duena_recibe_solo_su_lista_sin_datos_sensibles_y_sin_organizer_email_no_hay_copia(
    make_account, enroll, club, category, lap, emails, expire_deadline, db_session, monkeypatch
):
    monkeypatch.delenv("ORGANIZER_EMAIL", raising=False)
    owner, other = make_account("instructora@correo.test"), make_account("otra@correo.test")
    second = make_account("dos@correo.test")
    make_account("sin-atletas@correo.test")
    not_enrolled = make_account("sin-inscribir@correo.test")
    db_session.add(Athlete(name="Sin Inscribir", birth_date=datetime.date(2012, 5, 1), gender=Gender.MALE, grade=Grade.KUP_6, weight_kg=40, club_id=club["id"], account_id=not_enrolled.id))
    ana = enroll(owner, name="Ana Gomez")
    enroll(owner, registered_by=other, name="Beto Ruiz")  # se agrupa por la cuenta dueña del atleta, no por quien lo inscribió
    enroll(owner, name="Inscrita Por El Organizador")
    enroll(second, name="Solo Del Dos")
    # Caso 2b: una inscripción de poomsae va con su modalidad.
    combat = db_session.get(Category, category["id"])
    poomsae = Category(
        tournament_id=combat.tournament_id, discipline=Discipline.POOMSAE, gender=combat.gender, age_label=combat.age_label,
        min_age=combat.min_age, max_age=combat.max_age, weight_label="Todos los pesos", grade_group_id=combat.grade_group_id,
        age_division_id=combat.age_division_id,
    )
    db_session.add(poomsae)
    db_session.flush()
    db_session.add(Registration(athlete_id=ana["id"], category_id=poomsae.id, weigh_in_status=WeighInStatus.NOT_REQUIRED))
    db_session.commit()

    expire_deadline()
    lap()

    by_recipient = {email.to_email: email for email in emails()}
    assert sorted(by_recipient) == ["dos@correo.test", "instructora@correo.test"]  # caso 3: sin atletas inscritos, sin correo
    email = by_recipient["instructora@correo.test"]
    assert email.account_id == owner.id and "Copa Nacional" in email.subject
    for text in ("Copa Nacional", "15/11/2026", "San Salvador", "Ana Gomez", "Beto Ruiz", "Inscrita Por El Organizador", category["name"], "Combate"):
        assert text in email.body, text
    assert f"- Ana Gomez: {category['name']} (Combate)" in email.body
    assert f"- Ana Gomez: {poomsae.name} (Poomsae)" in email.body
    assert "Solo Del Dos" not in email.body
    assert "Solo Del Dos" in by_recipient["dos@correo.test"].body and "Ana Gomez" not in by_recipient["dos@correo.test"].body
    for email in by_recipient.values():  # nunca lleva CI, fecha de nacimiento ni peso
        text = email.body + email.subject
        assert not any(str(8000000 + n) in text for n in range(1, 5)) and "2012" not in text and "40.5" not in text and "40,5" not in text


def test_caso_4_la_copia_del_organizador_es_un_solo_correo_con_la_lista_de_cada_cuenta_incluida_una_desactivada(
    make_account, enroll, organizer, db_session, lap, emails, expire_deadline
):
    first, second, inactive = make_account("uno@correo.test"), make_account("dos@correo.test"), make_account("inactiva@correo.test")
    enroll(first, name="Del Uno")
    enroll(second, name="Del Dos")
    enroll(inactive, name="De La Inactiva")
    enroll(None, name="Sin Cuenta Alguna")
    inactive.is_active = False
    db_session.commit()

    expire_deadline()
    lap()

    by_recipient = {email.to_email: email for email in emails()}
    assert sorted(by_recipient) == sorted(["uno@correo.test", "dos@correo.test", ORGANIZER])  # la desactivada no recibe el suyo
    copy = by_recipient[ORGANIZER]
    assert copy.account_id is None
    for text in ("uno@correo.test", "Del Uno", "dos@correo.test", "Del Dos", "inactiva@correo.test", "De La Inactiva"):
        assert text in copy.body, text
    assert "Sin Cuenta Alguna" not in copy.body
    assert "De La Inactiva" not in by_recipient["dos@correo.test"].body


def test_casos_5_9_una_sola_vez_ni_en_la_vuelta_siguiente_ni_con_dos_sesiones_ni_con_los_cambios_del_admin(
    client, club, category, tournament, make_account, enroll, organizer, lap, emails, queued_at, _test_db, clock, db_session,
    expire_deadline, find_category,
):
    account = make_account()
    first = enroll(account)
    expire_deadline()
    lap()
    count, mark = len(emails()), queued_at()
    assert count > 0 and mark is not None

    lap()
    lap(RecordingMailer())
    for _ in range(2):  # dos sesiones a la vez
        with _test_db() as db:
            assert closing_emails.queue_closing_emails(db, tournament["id"], clock.utc_now(), True) == []
    # Fila 9 de «El admin corrige hasta iniciar»: inscribir, retirar, cambiar de categoría y editar atletas en el Pesaje.
    late = client.post("/api/v1/athletes", json={
        "name": "Inscrito Tarde", "ci": "7000001", "birth_date": "2012-05-01", "gender": "male", "grade": "kup_6",
        "weight_kg": 39, "club_id": club["id"]}).json()
    late_registration = client.post("/api/v1/registrations", json={"athlete_id": late["id"], "category_id": category["id"]})
    assert late_registration.status_code == 201
    other = find_category(tournament["id"], "male", "Cadete", "41.1–45 kg")
    moved = client.patch(f"/api/v1/athletes/{first['id']}", params={"confirm_withdrawal": True}, json={"weight_kg": 43})
    assert moved.json()["moved_registrations"][0]["category_id"] == other["id"]
    registration_id = moved.json()["moved_registrations"][0]["registration_id"]
    assert client.patch(f"/api/v1/registrations/{registration_id}", json={"category_id": other["id"]}).status_code == 200
    assert client.delete(f"/api/v1/registrations/{late_registration.json()['id']}").status_code == 204
    # Una inscripción que entra directo en la base, sin pasar por la API.
    direct = Athlete(name="Inscrito Directo", birth_date=datetime.date(2012, 5, 1), gender=Gender.MALE, grade=Grade.KUP_6, weight_kg=40, club_id=club["id"], account_id=account.id)
    db_session.add(direct)
    db_session.flush()
    db_session.add(Registration(athlete_id=direct.id, category_id=category["id"]))
    db_session.commit()
    lap()
    lap()

    assert len(emails()) == count
    assert queued_at() == mark


def test_casos_6_7_con_clave_salen_con_sent_at_y_un_fallo_se_reintenta_hasta_cinco_veces_sin_frenar_a_los_demas(
    make_account, enroll, lap, emails, expire_deadline, clock
):
    for email in ("bien@correo.test", "falla@correo.test", "recupera@correo.test"):
        enroll(make_account(email))
    mailer = RecordingMailer(failing_for=["falla@correo.test", "recupera@correo.test"])
    status = lambda: {email.to_email: (email.status, email.attempts) for email in emails()}

    expire_deadline()
    lap(mailer)
    assert status() == {
        "bien@correo.test": (OutboxStatus.SENT, 0),
        "falla@correo.test": (OutboxStatus.PENDING, 1),
        "recupera@correo.test": (OutboxStatus.PENDING, 1),
    }
    sent = next(email for email in emails() if email.to_email == "bien@correo.test")
    assert sent.sent_at == clock.utc_now().replace(tzinfo=None)
    assert all("503" in email.last_error for email in emails() if email.status == OutboxStatus.PENDING)
    assert [to for to, _, _ in mailer.sent] == ["bien@correo.test"]

    mailer.failing_for.discard("recupera@correo.test")
    for _ in range(6):
        expire_deadline()
        lap(mailer)
    assert status()["recupera@correo.test"] == (OutboxStatus.SENT, 1)
    assert status()["falla@correo.test"] == (OutboxStatus.FAILED, 5)
    assert [to for to, _, _ in mailer.sent] == ["bien@correo.test", "recupera@correo.test"]


def test_casos_8_8b_sin_clave_quedan_held_y_retry_los_vuelve_pending_con_clave(
    client, tournament, make_account, enroll, monkeypatch, lap, emails, db_session, expire_deadline
):
    monkeypatch.setenv("BREVO_API_KEY", "clave-de-prueba")
    assert client.post("/api/v1/tournaments/999/outbox/retry").status_code == 404
    monkeypatch.delenv("BREVO_API_KEY")
    assert client.post("/api/v1/tournaments/999/outbox/retry").status_code == 404
    for email in ("uno@correo.test", "dos@correo.test", "tres@correo.test"):
        enroll(make_account(email))
    expire_deadline()
    lap(None)
    assert [email.status for email in emails()] == [OutboxStatus.HELD] * 3
    mailer = RecordingMailer()
    lap(mailer)  # si después hay clave, no salen solos
    assert [email.status for email in emails()] == [OutboxStatus.HELD] * 3 and mailer.sent == []

    resp = client.post(f"/api/v1/tournaments/{tournament['id']}/outbox/retry")
    assert (resp.status_code, resp.json()["detail"]) == (409, "No hay clave de Brevo configurada")
    assert [email.status for email in emails()] == [OutboxStatus.HELD] * 3

    held_ids = [email.id for email in emails()]
    db_session.get(OutboxEmail, held_ids[1]).status = OutboxStatus.FAILED
    db_session.get(OutboxEmail, held_ids[1]).attempts = 5
    db_session.get(OutboxEmail, held_ids[1]).last_error = "Brevo respondió 500"
    db_session.get(OutboxEmail, held_ids[2]).status = OutboxStatus.SENT
    db_session.commit()
    monkeypatch.setenv("BREVO_API_KEY", "clave-de-prueba")

    resp = client.post(f"/api/v1/tournaments/{tournament['id']}/outbox/retry")

    assert resp.status_code == 200
    by_id = {item["id"]: item for item in resp.json()}
    assert [item["id"] for item in resp.json()] == held_ids
    assert by_id[held_ids[0]]["status"] == "pending" and by_id[held_ids[0]]["attempts"] == 0
    assert by_id[held_ids[1]]["status"] == "pending" and by_id[held_ids[1]]["attempts"] == 0
    assert by_id[held_ids[1]]["last_error"] is None
    assert by_id[held_ids[2]]["status"] == "sent"
    lap(mailer)
    assert sorted(to for to, _, _ in mailer.sent) == ["dos@correo.test", "uno@correo.test"]


def test_caso_9_get_outbox_lista_los_correos_del_torneo_por_id_sin_mezclar_otros_y_solo_para_el_admin(
    client, anon_client, tournament, make_account, enroll, organizer, lap, expire_deadline
):
    enroll(make_account("uno@correo.test"))
    expire_deadline()
    lap(None)

    resp = client.get(f"/api/v1/tournaments/{tournament['id']}/outbox")

    assert resp.status_code == 200
    items = resp.json()
    assert [item["to_email"] for item in items] == ["uno@correo.test", ORGANIZER]
    assert items == sorted(items, key=lambda item: item["id"])
    assert set(items[0]) == {
        "id", "tournament_id", "account_id", "to_email", "subject", "body", "status", "attempts", "last_error", "created_at", "sent_at",
    }
    assert items[0]["status"] == "held"
    other = client.post("/api/v1/tournaments", json={"name": "Otro", "date": "2026-11-15", "location": "X"}).json()
    assert client.get(f"/api/v1/tournaments/{other['id']}/outbox").json() == []
    assert client.get("/api/v1/tournaments/999/outbox").status_code == 404
    assert anon_client.get(f"/api/v1/tournaments/{tournament['id']}/outbox").status_code == 401


def test_caso_10_el_vigilante_revisa_al_arrancar_y_cada_intervalo_y_el_error_de_una_vuelta_va_al_log_sin_detenerlo(monkeypatch, caplog):
    calls = []

    def fake_run_once(session_factory, mailer, now):
        calls.append(now)
        if len(calls) == 1:
            raise RuntimeError("la base no contesta")

    monkeypatch.setattr(closing_emails, "run_once", fake_run_once)

    async def scenario():
        task = asyncio.create_task(closing_emails.watch(lambda: None, lambda: None, interval=0.01))
        await asyncio.sleep(0.3)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    with caplog.at_level(logging.ERROR):
        asyncio.run(scenario())

    assert len(calls) >= 3
    assert "la base no contesta" in caplog.text


def test_caso_10_la_app_arranca_el_vigilante_en_el_lifespan_y_lo_para_al_cerrar_salvo_en_los_tests(monkeypatch):
    events = []

    async def fake_watch(*args, **kwargs):
        events.append("start")
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            events.append("stop")
            raise

    monkeypatch.setattr(app.main, "watch", fake_watch)
    with TestClient(app.main.app):  # CLOSING_EMAILS_WATCHER=off en conftest: en los tests no corre solo
        time.sleep(0.05)
    assert events == []

    monkeypatch.setenv("CLOSING_EMAILS_WATCHER", "on")
    with TestClient(app.main.app):
        deadline = time.monotonic() + 2
        while "start" not in events and time.monotonic() < deadline:
            time.sleep(0.01)
        assert events == ["start"]

    assert events == ["start", "stop"]


def test_caso_12_la_migracion_marca_los_torneos_ya_vencidos_incluido_uno_en_pesaje_guardado_como_registration_open(
    tmp_path, monkeypatch
):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text

    url = f"sqlite:///{tmp_path / 'migracion.db'}"
    monkeypatch.setattr("app.database.DATABASE_URL", url)  # alembic/env.py la lee al correr
    config = Config()  # sin .ini: así env.py no reconfigura el logging de la suite
    config.set_main_option("script_location", str(Path(__file__).parents[1] / "alembic"))
    command.upgrade(config, "c6a1f3e9d482")
    engine = create_engine(url)
    past, future = "2025-01-01 00:00:00", "2999-01-01 00:00:00"
    rows = {  # nombre → (estado guardado, fecha límite, ¿queda marcado?)
        "en_curso": ("IN_PROGRESS", past, True),
        "finalizado": ("FINISHED", past, True),
        "pesaje_guardado_abierto": ("REGISTRATION_OPEN", past, True),
        "abierto": ("REGISTRATION_OPEN", future, False),
        "abierto_sin_fecha": ("REGISTRATION_OPEN", None, False),
        "borrador_con_fecha_vencida": ("DRAFT", past, False),
    }
    with engine.begin() as connection:
        for name, (status, deadline, _) in rows.items():
            connection.execute(
                text(
                    "INSERT INTO tournaments (name, date, location, status, registration_deadline) "
                    "VALUES (:name, '2026-11-15', 'Sede', :status, :deadline)"
                ),
                {"name": name, "status": status, "deadline": deadline},
            )

    command.upgrade(config, "d8e3a5f1c724")

    with engine.connect() as connection:
        marked = {name: queued is not None for name, queued in connection.execute(text("SELECT name, closing_emails_queued_at FROM tournaments"))}
    engine.dispose()
    assert marked == {name: expected for name, (_, _, expected) in rows.items()}


def test_caso_14_ningun_flujo_de_cuenta_pasa_por_la_bandeja(
    client, anon_client, enroll, make_account, emails, monkeypatch
):
    """Verificar el correo, restablecer la contraseña y el primer login son de Firebase: la API no encola nada."""
    from app.services import firebase_auth
    from app.main import app as fastapi_app
    from tests.firebase_double import FirebaseDouble

    calls = []
    monkeypatch.setattr(closing_emails, "enqueue", lambda *args, **kwargs: calls.append(args))
    firebase = FirebaseDouble()
    monkeypatch.setenv("FIREBASE_PROJECT_ID", firebase.project_id)
    fastapi_app.dependency_overrides[firebase_auth.get_signing_key] = lambda: firebase.signing_key
    enroll(make_account())

    for token in (firebase.id_token(uid="nueva"), firebase.id_token(uid="sin-verificar", email_verified=False)):
        for path in ("/api/v1/account", "/api/v1/account/athletes", "/api/v1/account/registrations"):
            assert anon_client.get(path, headers={"Authorization": f"Bearer {token}"}).status_code < 500

    assert calls == [] and emails() == []
