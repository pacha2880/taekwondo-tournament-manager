"""Envío con Brevo y la bandeja (tabla «Correo al vencer la fecha límite» de la 0.13.0 en docs/BACKLOG.md)."""

import datetime
import json
import logging

import httpx
import pytest
from sqlalchemy import select

from app.models import OutboxEmail, OutboxStatus
from app.services import mailer as mailer_module
from app.services.mailer import BrevoMailer, MailerAuthError, MailerError, enqueue, mailer_from_env, send_pending

NOW = datetime.datetime(2026, 12, 10, 12, 0, tzinfo=datetime.timezone.utc)


def brevo_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_caso_6_brevo_recibe_el_correo_con_la_clave_el_remitente_y_el_contenido():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(201, json={"messageId": "<1@brevo>"})

    BrevoMailer("clave-123", "torneos@club.test", brevo_client(handler)).send("ana@correo.test", "Asunto", "Hola\n<Ana> & co")

    (request,) = seen
    assert str(request.url) == "https://api.brevo.com/v3/smtp/email" and request.method == "POST"
    assert request.headers["api-key"] == "clave-123"
    payload = json.loads(request.content)
    assert payload["sender"]["email"] == "torneos@club.test"
    assert payload["to"] == [{"email": "ana@correo.test"}]
    assert payload["subject"] == "Asunto"
    assert payload["textContent"] == "Hola\n<Ana> & co"
    assert "&lt;Ana&gt; &amp; co" in payload["htmlContent"] and "<br>" in payload["htmlContent"]


@pytest.mark.parametrize("status", [400, 401, 429, 500, 503])
def test_caso_7_brevo_con_error_http_levanta_mailer_error(status):
    mailer = BrevoMailer("clave", "torneos@club.test", brevo_client(lambda request: httpx.Response(status, json={"message": "no"})))

    with pytest.raises(MailerError) as error:
        mailer.send("ana@correo.test", "Asunto", "Cuerpo")

    assert str(status) in str(error.value)


def test_caso_7_un_error_de_red_levanta_mailer_error():
    def handler(request):
        raise httpx.ConnectError("sin red")

    with pytest.raises(MailerError):
        BrevoMailer("clave", "torneos@club.test", brevo_client(handler)).send("ana@correo.test", "Asunto", "Cuerpo")


def test_la_clave_no_aparece_en_el_mensaje_de_error():
    mailer = BrevoMailer("clave-secreta-777", "torneos@club.test", brevo_client(lambda request: httpx.Response(401, text="clave-secreta-777")))

    with pytest.raises(MailerError) as error:
        mailer.send("ana@correo.test", "Asunto", "Cuerpo")

    assert "clave-secreta-777" not in str(error.value)


def test_caso_6_mailer_from_env_sin_clave_es_none_y_con_clave_sin_remitente_falla_rapido(monkeypatch):
    monkeypatch.delenv("BREVO_API_KEY", raising=False)
    monkeypatch.delenv("MAIL_FROM", raising=False)
    assert mailer_from_env() is None

    monkeypatch.setenv("BREVO_API_KEY", "clave")
    with pytest.raises(RuntimeError, match="MAIL_FROM"):
        mailer_from_env()

    monkeypatch.setenv("MAIL_FROM", "torneos@club.test")
    assert isinstance(mailer_from_env(), BrevoMailer)


def test_caso_6_y_8_enqueue_deja_pending_con_brevo_y_held_sin_el(db_session, tournament):
    pending = enqueue(db_session, tournament["id"], "a@correo.test", "A", "cuerpo", None, NOW, mailer_configured=True)
    held = enqueue(db_session, tournament["id"], "b@correo.test", "B", "cuerpo", None, NOW, mailer_configured=False)

    assert pending.status == OutboxStatus.PENDING and held.status == OutboxStatus.HELD
    assert pending.attempts == 0 and pending.created_at == NOW.replace(tzinfo=None) and pending.id is not None


def test_el_limite_diario_deja_el_resto_pending_para_otro_dia(db_session, tournament, monkeypatch):
    monkeypatch.setattr(mailer_module, "DAILY_LIMIT", 2)
    for n in range(3):
        enqueue(db_session, tournament["id"], f"{n}@correo.test", "A", "cuerpo", None, NOW, mailer_configured=True)
    db_session.commit()
    sent = []

    class Mailer:
        def send(self, to, subject, body):
            sent.append(to)

    assert send_pending(db_session, Mailer(), NOW) == 2
    assert send_pending(db_session, Mailer(), NOW) == 0
    statuses = [email.status for email in db_session.scalars(select(OutboxEmail).order_by(OutboxEmail.id))]
    assert statuses == [OutboxStatus.SENT, OutboxStatus.SENT, OutboxStatus.PENDING]

    assert send_pending(db_session, Mailer(), NOW + datetime.timedelta(days=1)) == 1
    assert sent == ["0@correo.test", "1@correo.test", "2@correo.test"]


def _queue(db, tournament_id, count):
    for n in range(count):
        enqueue(db, tournament_id, f"{n}@correo.test", "A", "cuerpo", None, NOW, mailer_configured=True)
    db.commit()


def test_la_clave_rechazada_por_brevo_deja_held_sin_gastar_intentos_y_corta_la_vuelta(db_session, tournament, caplog):
    _queue(db_session, tournament["id"], 3)
    calls = []

    class Rejected:
        def send(self, to, subject, body):
            calls.append(to)
            raise MailerAuthError("Brevo respondió 401: Key not found")

    with caplog.at_level(logging.WARNING):
        assert send_pending(db_session, Rejected(), NOW) == 0

    emails = list(db_session.scalars(select(OutboxEmail).order_by(OutboxEmail.id)))
    assert [e.status for e in emails] == [OutboxStatus.HELD, OutboxStatus.PENDING, OutboxStatus.PENDING]
    assert emails[0].attempts == 0 and "401" in emails[0].last_error and calls == ["0@correo.test"]
    assert "Brevo rechazó la clave" in caplog.text


def test_brevo_401_y_403_son_mailer_auth_error_y_los_demas_no():
    for status, expected in [(401, MailerAuthError), (403, MailerAuthError), (400, MailerError), (500, MailerError)]:
        mailer = BrevoMailer("clave", "torneos@club.test", brevo_client(lambda request, s=status: httpx.Response(s)))
        with pytest.raises(MailerError) as error:
            mailer.send("ana@correo.test", "A", "c")
        assert type(error.value) is expected


def test_cualquier_excepcion_al_enviar_cuenta_como_intento_y_se_registra_sin_la_clave(db_session, tournament, caplog):
    _queue(db_session, tournament["id"], 2)

    class Broken:
        def send(self, to, subject, body):
            if to.startswith("0"):
                raise ValueError("clave-secreta no es un correo")

    with caplog.at_level(logging.WARNING):
        assert send_pending(db_session, Broken(), NOW) == 1

    first, second = db_session.scalars(select(OutboxEmail).order_by(OutboxEmail.id))
    assert (first.status, first.attempts) == (OutboxStatus.PENDING, 1) and second.status == OutboxStatus.SENT
    assert "No se pudo enviar el correo" in caplog.text


def test_un_correo_ya_tomado_por_otra_vuelta_se_salta(db_session, tournament, _test_db):
    _queue(db_session, tournament["id"], 2)
    sent = []

    class OtherLapTakesTheSecond:
        def send(self, to, subject, body):
            sent.append(to)
            with _test_db() as other:  # otra vuelta manda el segundo mientras esta manda el primero
                other.get(OutboxEmail, 2).status = OutboxStatus.SENT
                other.commit()

    assert send_pending(db_session, OtherLapTakesTheSecond(), NOW) == 1
    assert sent == ["0@correo.test"]
