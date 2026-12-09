"""Envío de correos y su bandeja (tabla «Correo al vencer la fecha límite» de la 0.13.0 en docs/BACKLOG.md).

Todo correo pasa por la bandeja (`OutboxEmail`): se guarda en la misma transacción que lo genera y se envía después.
Con `BREVO_API_KEY` sale por la API de Brevo (`httpx`); sin ella queda `held`, visible al admin y sin enviarse. Cada
función hace flush, no commit: lo hace quien llama.
"""

import datetime
from typing import Protocol

import httpx
from sqlalchemy.orm import Session

from app.models import OutboxEmail

BREVO_SEND_URL = "https://api.brevo.com/v3/smtp/email"
# Intentos con Brevo antes de dejar un correo `failed`.
MAX_ATTEMPTS = 5


class MailerError(Exception):
    """Brevo no aceptó el correo (red, `4xx` o `5xx`); el mensaje va a `OutboxEmail.last_error`."""


class Mailer(Protocol):
    def send(self, to: str, subject: str, body: str) -> None:
        """Envía un correo en texto plano; `MailerError` si no sale."""


class BrevoMailer:
    """`Mailer` con la API transaccional de Brevo (`POST /v3/smtp/email`, cabecera `api-key`)."""

    def __init__(self, api_key: str, sender: str, client: httpx.Client | None = None):
        raise NotImplementedError("0.13.0: carril de correos")

    def send(self, to: str, subject: str, body: str) -> None:
        raise NotImplementedError("0.13.0: carril de correos")


def mailer_from_env() -> Mailer | None:
    """`BrevoMailer` con `BREVO_API_KEY` y `MAIL_FROM`; `None` sin clave (los correos quedan en la bandeja). Con clave y
    sin `MAIL_FROM`, error al arrancar: fallar rápido antes que perder correos."""
    raise NotImplementedError("0.13.0: carril de correos")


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
    raise NotImplementedError("0.13.0: carril de correos")


def send_pending(db: Session, mailer: Mailer, now: datetime.datetime) -> int:
    """Intenta cada correo `pending`: si sale, `sent` y `sent_at`; si falla, `attempts` + 1 y `last_error`, y con
    `MAX_ATTEMPTS` pasa a `failed`. Uno que falla no frena a los demás. Devuelve cuántos salieron."""
    raise NotImplementedError("0.13.0: carril de correos")
