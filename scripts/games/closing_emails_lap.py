import json
import os

import httpx

from app.services import closing_emails, mailer

DEFAULT_SETTINGS = {
    "BREVO_API_KEY": "clave-de-correos-del-juez",
    "MAIL_FROM": "Copa Inventada <avisos@torneo.example>",
    "ORGANIZER_EMAIL": "organizador@torneo.example",
}


def configure(settings=None):
    for name, value in (DEFAULT_SETTINGS | (settings or {})).items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


def clear_settings():
    configure(dict.fromkeys(DEFAULT_SETTINGS))


def run_lap(sessions, now, answers):
    sent = []

    def brevo(request):
        assert str(request.url) == mailer.BREVO_SEND_URL and request.headers["api-key"] == DEFAULT_SETTINGS["BREVO_API_KEY"]
        email = json.loads(request.content)
        sent.append(email)
        answer = answers.get(email["to"][0]["email"], {"status": 201})
        if answer == "unreachable":
            raise httpx.ConnectError("sin red")
        return httpx.Response(answer["status"], json={"message": answer["message"]} if "message" in answer else {})

    configured = mailer.mailer_from_env()
    if configured:
        configured._client = httpx.Client(transport=httpx.MockTransport(brevo))
    closing_emails.run_once(sessions, configured, now)
    return sent
