import asyncio
import contextlib
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from app.api import (
    account,
    accounts,
    areas,
    athletes,
    auth,
    awards,
    brackets,
    categories,
    category_structure,
    clubs,
    exhibition,
    live,
    matches,
    outbox,
    poomsae,
    registrations,
    team_users,
    tournaments,
)
from app.api_docs import API_DESCRIPTION, TAG_SYSTEM, TAGS_METADATA
from app.config import check_production_settings, closing_emails_watcher_enabled, cors_origins
from app.cors import add_cors
from app.database import get_session_factory
from app.errors import add_error_handlers
from app.services.closing_emails import watch
from app.services.mailer import mailer_from_env
from app.version import __version__

check_production_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Arranca el vigilante de los correos de cierre y lo para al apagar (DECISIONS 2026-12-04, correos con Brevo)."""
    if not closing_emails_watcher_enabled():
        yield
        return
    mailer = mailer_from_env()  # una clave sin remitente impide el arranque; un solo mailer (y su conexión) para todo el proceso
    task = asyncio.create_task(watch(get_session_factory(), lambda: mailer))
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

app.include_router(auth.router)
app.include_router(clubs.router)
app.include_router(athletes.router)
app.include_router(tournaments.router)
app.include_router(categories.router)
app.include_router(category_structure.router)
app.include_router(registrations.router)
app.include_router(brackets.router)
app.include_router(exhibition.router)
app.include_router(matches.router)
app.include_router(areas.router)
app.include_router(live.router)
app.include_router(team_users.router)
app.include_router(awards.router)
app.include_router(account.router)
app.include_router(accounts.router)
app.include_router(outbox.router)
app.include_router(poomsae.router)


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
