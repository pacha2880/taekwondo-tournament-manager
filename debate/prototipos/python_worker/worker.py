import datetime
import os

from workers import WorkerEntrypoint, asgi

from app.config import check_production_settings
from app.database import SessionLocal, connect_to
from app.main import app
from app.services.closing_emails import run_once
from app.services.mailer import mailer_from_env

SETTINGS = ("APP_ENV", "SECRET_KEY", "ADMIN_USERNAME", "ADMIN_PASSWORD", "CORS_ORIGINS", "FIREBASE_PROJECT_ID",
            "BREVO_API_KEY", "MAIL_FROM", "ORGANIZER_EMAIL")
_ready = False


def prepare_once(env) -> None:
    global _ready
    if _ready:
        return
    for name in SETTINGS:
        if value := getattr(env, name, None):
            os.environ[name] = str(value)
    check_production_settings()
    connect_to(env.HYPERDRIVE.connectionString)
    _ready = True


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        prepare_once(self.env)
        return await asgi.fetch(app, request, self.env, self.ctx)

    async def scheduled(self, controller, env, ctx):
        await self.env.NEAR_THE_DATABASE.send_due_emails()

    async def send_due_emails(self):
        prepare_once(self.env)
        run_once(SessionLocal, mailer_from_env(), datetime.datetime.now(datetime.timezone.utc))
