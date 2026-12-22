import html
from email.utils import parseaddr
from typing import Protocol

import httpx

from app import config

BREVO_SEND_URL = "https://api.brevo.com/v3/smtp/email"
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
