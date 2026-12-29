import datetime
import json
import logging

import httpx
import pytest
from sqlalchemy import select

from app.models import OutboxEmail, OutboxStatus
from app.services import outbox
from app.services.mailer import (
    BrevoMailer, MailerAuthError, MailerError, MailerUnavailableError, mailer_from_env,
)
from app.services.outbox import enqueue, send_pending

NOW = datetime.datetime(2026, 12, 10, 12, 0, tzinfo=datetime.timezone.utc)


def brevo_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_brevo_recibe_el_correo_con_la_clave_el_remitente_y_el_contenido():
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


def _send_error(response, api_key="clave"):
    mailer = BrevoMailer(api_key, "torneos@club.test", brevo_client(lambda request: response))
    with pytest.raises(MailerError) as error:
        mailer.send("ana@correo.test", "Asunto", "Cuerpo")
    return error.value


def test_un_error_http_o_de_red_levanta_mailer_error_y_401_o_403_son_de_autenticacion():
    for status in [400, 401, 403, 429, 500, 503]:
        error = _send_error(httpx.Response(status, json={"message": "no"}))

        assert f"Brevo respondió {status}: no" == str(error)
        assert (type(error) is MailerAuthError) == (status in (401, 403)), status
        assert (type(error) is MailerUnavailableError) == (status in (429, 500, 503)), status

    def handler(request):
        raise httpx.ConnectError("sin red")

    with pytest.raises(MailerUnavailableError):
        BrevoMailer("clave", "torneos@club.test", brevo_client(handler)).send("ana@correo.test", "Asunto", "Cuerpo")


def test_la_clave_no_aparece_en_el_mensaje_de_error():
    assert "clave-secreta-777" not in str(_send_error(httpx.Response(401, text="clave-secreta-777"), "clave-secreta-777"))

    echoed = httpx.Response(401, json={"message": "Key clave-secreta-777 not found"})
    assert str(_send_error(echoed, "clave-secreta-777")) == "Brevo respondió 401: Key [clave oculta] not found"


def test_la_clave_que_brevo_repite_no_llega_a_last_error_ni_al_log(db_session, tournament, caplog):
    key = "xkeysib-secreta-777"
    echoed = {"message": f"Key {key} not found"}
    mailer = BrevoMailer(key, "torneos@club.test", brevo_client(lambda request: httpx.Response(401, json=echoed)))
    email = enqueue(db_session, tournament["id"], "ana@correo.test", "Asunto", "Cuerpo", None, NOW, mailer_configured=True)
    db_session.commit()

    with caplog.at_level(logging.WARNING):
        send_pending(db_session, mailer, NOW)

    db_session.refresh(email)
    assert email.status == OutboxStatus.HELD
    assert key not in email.last_error and key not in caplog.text


def test_mailer_from_env_sin_clave_es_none_y_con_clave_sin_remitente_falla_rapido(monkeypatch):
    monkeypatch.delenv("BREVO_API_KEY", raising=False)
    monkeypatch.delenv("MAIL_FROM", raising=False)
    assert mailer_from_env() is None

    monkeypatch.setenv("BREVO_API_KEY", "clave")
    with pytest.raises(RuntimeError, match="MAIL_FROM"):
        mailer_from_env()

    monkeypatch.setenv("MAIL_FROM", "torneos@club.test")
    assert isinstance(mailer_from_env(), BrevoMailer)


def test_enqueue_deja_pending_con_brevo_y_held_sin_el(db_session, tournament):
    pending = enqueue(db_session, tournament["id"], "a@correo.test", "A", "cuerpo", None, NOW, mailer_configured=True)
    held = enqueue(db_session, tournament["id"], "b@correo.test", "B", "cuerpo", None, NOW, mailer_configured=False)

    assert pending.status == OutboxStatus.PENDING and held.status == OutboxStatus.HELD
    assert pending.attempts == 0 and pending.created_at == NOW.replace(tzinfo=None) and pending.id is not None


def test_el_limite_diario_deja_el_resto_pending_para_otro_dia(db_session, tournament, monkeypatch):
    monkeypatch.setattr(outbox, "DAILY_LIMIT", 2)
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


def _records_that_alert(caplog):
    return [record.getMessage() for record in caplog.records if record.levelno >= logging.ERROR]


def test_la_clave_rechazada_por_brevo_deja_held_sin_gastar_intentos_y_corta_la_vuelta(
    db_session, tournament, caplog
):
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
    (alerting,) = _records_that_alert(caplog)
    assert "Brevo rechazó la clave" in alerting


def test_cualquier_excepcion_al_enviar_cuenta_como_intento_y_se_registra_sin_la_clave(
    db_session, tournament, caplog
):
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


def test_con_brevo_caido_solo_el_primer_correo_gasta_un_intento_y_la_vuelta_se_corta(
    db_session, tournament, caplog
):
    _queue(db_session, tournament["id"], 3)
    calls = []

    class BrevoDown:
        def send(self, to, subject, body):
            calls.append(to)
            raise MailerUnavailableError("Brevo respondió 503: Service Unavailable")

    with caplog.at_level(logging.WARNING):
        for _ in range(outbox.MAX_ATTEMPTS):
            assert send_pending(db_session, BrevoDown(), NOW) == 0

    emails = list(db_session.scalars(select(OutboxEmail).order_by(OutboxEmail.id)))
    assert [(e.status, e.attempts) for e in emails] == [
        (OutboxStatus.FAILED, outbox.MAX_ATTEMPTS),
        (OutboxStatus.PENDING, 0),
        (OutboxStatus.PENDING, 0),
    ]
    assert calls == ["0@correo.test"] * outbox.MAX_ATTEMPTS
    assert "503" in emails[0].last_error and "Brevo no está disponible" in caplog.text
    (alerting,) = _records_that_alert(caplog)
    assert "agotó sus intentos" in alerting

    assert send_pending(db_session, BrevoDown(), NOW) == 0
    assert calls[-1] == "1@correo.test"


def test_un_correo_ya_tomado_por_otra_vuelta_se_salta(db_session, tournament, _test_db):
    _queue(db_session, tournament["id"], 2)
    sent = []

    class OtherLapTakesTheSecond:
        def send(self, to, subject, body):
            sent.append(to)
            with _test_db() as other:
                other.get(OutboxEmail, 2).status = OutboxStatus.SENT
                other.commit()

    assert send_pending(db_session, OtherLapTakesTheSecond(), NOW) == 1
    assert sent == ["0@correo.test"]
