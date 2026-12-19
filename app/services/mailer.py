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
MAX_ATTEMPTS = 5
logger = logging.getLogger(__name__)
DAILY_LIMIT = 300
SEND_TIMEOUT_SECONDS = 10


class MailerError(Exception):
    pass


class MailerAuthError(MailerError):
    pass


class MailerUnavailableError(MailerError):
    pass


class Mailer(Protocol):
    def send(self, to: str, subject: str, body: str) -> None:
        ...


class BrevoMailer:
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
            raise MailerUnavailableError(f"No se pudo contactar a Brevo ({type(error).__name__})") from error
        if response.status_code >= 400:
            raise _error_class_for(response.status_code)(
                f"Brevo respondió {response.status_code}: {_brevo_message(response, self._api_key)}"
            )


BREVO_REJECTS_THE_KEY = (401, 403)
BREVO_TOO_MANY_REQUESTS = 429


def _error_class_for(status_code: int) -> type[MailerError]:
    if status_code in BREVO_REJECTS_THE_KEY:
        return MailerAuthError
    if status_code == BREVO_TOO_MANY_REQUESTS or status_code >= 500:
        return MailerUnavailableError
    return MailerError


API_KEY_PLACEHOLDER = "[clave oculta]"


def _brevo_message(response: httpx.Response, api_key: str) -> str:
    try:
        message = str(response.json()["message"])
    except (ValueError, KeyError, TypeError):
        return "sin detalle"
    return message.replace(api_key, API_KEY_PLACEHOLDER)[:300]


def mailer_from_env() -> Mailer | None:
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
        except MailerUnavailableError as error:
            logger.warning(
                "Brevo no está disponible; la vuelta se corta en el correo %s (intento %s): %s",
                email.id, email.attempts + 1, error,
            )
            _count_failed_attempt(email, error)
            db.commit()
            break
        except Exception as error:
            logger.warning("No se pudo enviar el correo %s (intento %s): %s", email.id, email.attempts + 1, error)
            _count_failed_attempt(email, error)
        else:
            email.status = OutboxStatus.SENT
            email.sent_at = now
            sent += 1
        db.commit()
    return sent


def _count_failed_attempt(email: OutboxEmail, error: Exception) -> None:
    email.attempts += 1
    email.last_error = str(error)[:500]
    if email.attempts >= MAX_ATTEMPTS:
        email.status = OutboxStatus.FAILED
