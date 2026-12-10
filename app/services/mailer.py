"""Envío de correos y su bandeja (tabla «Correo al vencer la fecha límite» de la 0.13.0 en docs/BACKLOG.md).

Todo correo pasa por la bandeja (`OutboxEmail`): se guarda en la misma transacción que lo genera y se envía después.
Con `BREVO_API_KEY` sale por la API de Brevo (`httpx`); sin ella queda `held`, visible al admin y sin enviarse.
`enqueue` hace flush y deja el commit a quien llama (va en la misma transacción que marca el torneo); `send_pending`
reclama cada correo con `FOR UPDATE SKIP LOCKED` y hace commit tras cada envío: dos vueltas a la vez no mandan el
mismo correo, y uno que ya salió no vuelve a `pending` si el proceso se cae a mitad de la vuelta.
"""

import datetime
import html
import logging
from email.utils import parseaddr
from typing import Protocol

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import config

from app.models import OutboxEmail, OutboxStatus

BREVO_SEND_URL = "https://api.brevo.com/v3/smtp/email"
# Intentos con Brevo antes de dejar un correo `failed`.
MAX_ATTEMPTS = 5
logger = logging.getLogger(__name__)
# Correos por día del plan gratuito de Brevo: los que sobran siguen `pending` para la vuelta del día siguiente.
DAILY_LIMIT = 300
SEND_TIMEOUT_SECONDS = 10


class MailerError(Exception):
    """Brevo no aceptó el correo (red, `4xx` o `5xx`); el mensaje va a `OutboxEmail.last_error`."""


class MailerAuthError(MailerError):
    """Brevo rechazó la clave (`401`/`403`): reintentar no sirve hasta que el admin la arregle, así que no gasta intentos."""


class Mailer(Protocol):
    def send(self, to: str, subject: str, body: str) -> None:
        """Envía un correo en texto plano; `MailerError` si no sale."""


class BrevoMailer:
    """`Mailer` con la API transaccional de Brevo (`POST /v3/smtp/email`, cabecera `api-key`)."""

    def __init__(self, api_key: str, sender: str, client: httpx.Client | None = None):
        self._api_key = api_key
        self._sender_name, self._sender_email = parseaddr(sender)
        self._client = client or httpx.Client(timeout=SEND_TIMEOUT_SECONDS)

    def send(self, to: str, subject: str, body: str) -> None:
        sender = {"email": self._sender_email}
        if self._sender_name:
            sender["name"] = self._sender_name
        payload = {
            "sender": sender,
            "to": [{"email": to}],
            "subject": subject,
            "textContent": body,
            "htmlContent": "<p>" + html.escape(body).replace("\n", "<br>\n") + "</p>",
        }
        try:
            response = self._client.post(BREVO_SEND_URL, headers={"api-key": self._api_key}, json=payload)
        except httpx.HTTPError as error:
            raise MailerError(f"No se pudo contactar a Brevo ({type(error).__name__})") from error
        if response.status_code >= 400:
            error = MailerAuthError if response.status_code in (401, 403) else MailerError
            raise error(f"Brevo respondió {response.status_code}: {_brevo_message(response)}")


def _brevo_message(response: httpx.Response) -> str:
    try:
        return str(response.json()["message"])[:300]
    except (ValueError, KeyError, TypeError):
        return "sin detalle"


def mailer_from_env() -> Mailer | None:
    """`BrevoMailer` con `BREVO_API_KEY` y `MAIL_FROM`; `None` sin clave (los correos quedan en la bandeja). Con clave y
    sin `MAIL_FROM`, error al arrancar: fallar rápido antes que perder correos."""
    api_key = config.brevo_api_key()
    if api_key is None:
        return None
    sender = config.mail_from()
    if sender is None:
        raise RuntimeError("BREVO_API_KEY requiere configurar MAIL_FROM (un remitente verificado en Brevo)")
    return BrevoMailer(api_key, sender)


def enqueue(
    db: Session,
    tournament_id: int,
    to_email: str,
    subject: str,
    body: str,
    account_id: int | None,
    now: datetime.datetime,
    mailer_configured: bool,
) -> OutboxEmail:
    """Guarda el correo en la bandeja: `pending` si hay Brevo, `held` si no."""
    email = OutboxEmail(
        tournament_id=tournament_id,
        account_id=account_id,
        to_email=to_email,
        subject=subject,
        body=body,
        status=OutboxStatus.PENDING if mailer_configured else OutboxStatus.HELD,
        created_at=now.replace(tzinfo=None),
    )
    db.add(email)
    db.flush()
    return email


def send_pending(db: Session, mailer: Mailer, now: datetime.datetime) -> int:
    """Intenta cada correo `pending`: si sale, `sent` y `sent_at`; si falla, `attempts` + 1 y `last_error`, y con
    `MAX_ATTEMPTS` pasa a `failed`. Uno que falla no frena a los demás. Si Brevo rechaza la clave (`401`/`403`) el correo
    queda `held` con el error, sin gastar intentos, y la vuelta se corta (los demás fallarían igual). Hoy salen como
    mucho `DAILY_LIMIT` correos (contando los ya enviados desde las 00:00 UTC); el resto sigue `pending`. Cada correo se
    reclama con `FOR UPDATE SKIP LOCKED` (en Postgres) antes de enviarlo: una vuelta simultánea lo salta. Devuelve
    cuántos salieron."""
    now = now.replace(tzinfo=None)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    sent_today = db.scalar(select(func.count()).select_from(OutboxEmail).where(OutboxEmail.sent_at >= day_start))
    pending_ids = db.scalars(
        select(OutboxEmail.id)
        .where(OutboxEmail.status == OutboxStatus.PENDING)
        .order_by(OutboxEmail.id)
        .limit(max(DAILY_LIMIT - sent_today, 0))
    ).all()
    sent = 0
    for email_id in pending_ids:
        email = db.scalar(
            select(OutboxEmail)
            .where(OutboxEmail.id == email_id, OutboxEmail.status == OutboxStatus.PENDING)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if email is None:
            continue
        try:
            mailer.send(email.to_email, email.subject, email.body)
        except MailerAuthError as error:
            logger.warning("Brevo rechazó la clave; el correo %s queda retenido: %s", email.id, error)
            email.status = OutboxStatus.HELD
            email.last_error = str(error)[:500]
            db.commit()
            break
        except Exception as error:
            logger.warning("No se pudo enviar el correo %s (intento %s): %s", email.id, email.attempts + 1, error)
            email.attempts += 1
            email.last_error = str(error)[:500]
            if email.attempts >= MAX_ATTEMPTS:
                email.status = OutboxStatus.FAILED
        else:
            email.status = OutboxStatus.SENT
            email.sent_at = now
            sent += 1
        db.commit()
    return sent
