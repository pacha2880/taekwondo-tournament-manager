import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from app.api import (
    account, accounts, alerts, areas, athletes, auth, awards, brackets, categories, category_structure, clubs, exhibition, live,
    matches, outbox, poomsae, registrations, team_users, tournaments,
)
from app.api_docs import API_DESCRIPTION, TAG_SYSTEM, TAGS_METADATA
from app.config import check_production_settings, closing_emails_watcher_enabled, cors_origins
from app.cors import add_cors
from app.database import get_session_factory
from app.errors import add_error_handlers
from app.services.alerts import client_from_env, errors_reported_to
from app.services.closing_emails import watch
from app.services.mailer import mailer_from_env
from app.version import __version__

check_production_settings()
logging.basicConfig()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    process_wide_mailer = mailer_from_env()
    with errors_reported_to(client_from_env()):
        if not closing_emails_watcher_enabled():
            yield
            return
        task = asyncio.create_task(watch(get_session_factory(), lambda: process_wide_mailer))
        yield
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(
    lifespan=lifespan,
    title="Torneos de Taekwondo API",
    version=__version__,
    description=API_DESCRIPTION,
    openapi_tags=TAGS_METADATA,
    generate_unique_id_function=lambda route: route.name,
)
add_cors(app, cors_origins())
add_error_handlers(app)

ROUTERS_IN_DOCS_ORDER = (
    auth, clubs, athletes, tournaments, categories, category_structure, registrations, brackets, exhibition, matches,
    areas, live, team_users, awards, account, accounts, outbox, poomsae,
    alerts,
)
for module in ROUTERS_IN_DOCS_ORDER:
    app.include_router(module.router)


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/docs")


@app.get(
    "/health",
    tags=[TAG_SYSTEM],
    summary="Estado del servicio",
    description="Responde `ok` y la versión desplegada. Sirve para comprobar que un deploy terminó.",
)
def health_check():
    return {"status": "ok", "version": __version__}
