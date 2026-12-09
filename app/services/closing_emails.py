"""Correos de cierre de inscripciones (tabla «Correo al vencer la fecha límite» de la 0.13.0 en docs/BACKLOG.md).

Sin cron: un vigilante dentro del proceso revisa al arrancar y cada minuto los torneos con la fecha límite vencida y sin
`closing_emails_queued_at`, arma los correos (uno por cuenta con atletas inscritos, más la copia del organizador), los
deja en la bandeja y marca el torneo, todo con el torneo bloqueado: salen una sola vez. Después envía la bandeja. Vale
con un solo proceso (un worker de uvicorn, DECISIONS 2026-12-07); con varios, el bloqueo igual evita repetirlos.
"""

import datetime
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.models import Account, OutboxEmail, Registration, Tournament
from app.services.mailer import Mailer, mailer_from_env

WATCH_INTERVAL_SECONDS = 60


def due_tournament_ids(db: Session, now: datetime.datetime) -> list[int]:
    """Torneos con la fecha límite vencida, que no están en `draft` y sin `closing_emails_queued_at` (incluye los que ya
    se iniciaron antes de la vuelta del vigilante)."""
    raise NotImplementedError("0.13.0: carril de correos")


def queue_closing_emails(
    db: Session, tournament_id: int, now: datetime.datetime, mailer_configured: bool
) -> list[OutboxEmail]:
    """Bloquea el torneo; si ya tiene la marca no hace nada (`[]`). Si no, encola un correo por cuenta con atletas
    suyos inscritos y uno a `ORGANIZER_EMAIL` con todas las listas (si está configurado), y marca el torneo."""
    raise NotImplementedError("0.13.0: carril de correos")


def account_email(tournament: Tournament, account: Account, registrations: list[Registration]) -> tuple[str, str]:
    """Asunto y cuerpo para una cuenta: el torneo (nombre, fecha y lugar) y, por atleta, nombre, categoría y modalidad.
    Nunca CI, fecha de nacimiento ni peso."""
    raise NotImplementedError("0.13.0: carril de correos")


def organizer_email(tournament: Tournament, lists: dict[Account, list[Registration]]) -> tuple[str, str]:
    """Asunto y cuerpo de la copia del organizador: la lista de cada cuenta, con su correo."""
    raise NotImplementedError("0.13.0: carril de correos")


def run_once(session_factory: Callable[[], Session], mailer: Mailer | None, now: datetime.datetime) -> None:
    """Una vuelta del vigilante: encola los torneos vencidos (un commit por torneo) y, con `mailer`, envía la bandeja."""
    raise NotImplementedError("0.13.0: carril de correos")


async def watch(
    session_factory: Callable[[], Session],
    mailer_factory: Callable[[], Mailer | None] = mailer_from_env,
    interval: float = WATCH_INTERVAL_SECONDS,
) -> None:
    """La tarea del vigilante (se arranca en el `lifespan` de la app): `run_once` al arrancar y cada `interval` segundos,
    en un hilo para no frenar el loop. El error de una vuelta va al log y no la detiene."""
    raise NotImplementedError("0.13.0: carril de correos")
