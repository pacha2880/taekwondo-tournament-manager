"""Correos de cierre de inscripciones (tabla «Correo al vencer la fecha límite» de la 0.13.0 en docs/BACKLOG.md).

Sin cron: un vigilante dentro del proceso revisa al arrancar y cada minuto los torneos con la fecha límite vencida y sin
`closing_emails_queued_at`, arma los correos (uno por cuenta con atletas inscritos, más la copia del organizador), los
deja en la bandeja y marca el torneo, todo con el torneo bloqueado: salen una sola vez. Después envía la bandeja. Vale
con un solo proceso (un worker de uvicorn, DECISIONS 2026-12-07); con varios, el bloqueo igual evita repetirlos.
"""

import asyncio
import datetime
import logging
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock, config
from app.models import Account, Athlete, Category, Discipline, OutboxEmail, Registration, Tournament, TournamentStatus
from app.services.mailer import Mailer, enqueue, mailer_from_env, send_pending

WATCH_INTERVAL_SECONDS = 60
DISCIPLINE_LABELS = {Discipline.SPARRING: "Combate", Discipline.POOMSAE: "Poomsae"}

logger = logging.getLogger(__name__)


def due_tournament_ids(db: Session, now: datetime.datetime) -> list[int]:
    """Torneos con la fecha límite vencida, que no están en `draft` y sin `closing_emails_queued_at` (incluye los que ya
    se iniciaron antes de la vuelta del vigilante)."""
    return list(
        db.scalars(
            select(Tournament.id)
            .where(
                Tournament.stored_status != TournamentStatus.DRAFT,
                Tournament.registration_deadline <= now.replace(tzinfo=None),
                Tournament.closing_emails_queued_at.is_(None),
            )
            .order_by(Tournament.id)
        )
    )


def queue_closing_emails(
    db: Session, tournament_id: int, now: datetime.datetime, mailer_configured: bool
) -> list[OutboxEmail]:
    """Bloquea el torneo; si ya tiene la marca no hace nada (`[]`). Si no, encola un correo por cuenta con atletas
    suyos inscritos y uno a `ORGANIZER_EMAIL` con todas las listas (si está configurado), y marca el torneo. Una cuenta
    desactivada no recibe el suyo, pero sus atletas van en la copia."""
    tournament = db.get(Tournament, tournament_id, populate_existing=True, with_for_update=True)
    if tournament is None or tournament.closing_emails_queued_at is not None:
        return []
    registrations = db.scalars(
        select(Registration)
        .join(Athlete, Registration.athlete_id == Athlete.id)
        .join(Category, Registration.category_id == Category.id)
        .where(Category.tournament_id == tournament_id, Athlete.account_id.is_not(None))
        .order_by(Athlete.account_id, Athlete.name, Registration.id)
    ).all()
    lists: dict[Account, list[Registration]] = {}
    for registration in registrations:
        lists.setdefault(registration.athlete.account, []).append(registration)

    queued = []
    for account, account_registrations in lists.items():
        if not account.is_active:  # sus atletas igual van en la copia del organizador
            continue
        subject, body = account_email(tournament, account, account_registrations)
        queued.append(enqueue(db, tournament_id, account.email, subject, body, account.id, now, mailer_configured))
    organizer = config.organizer_email()
    if lists and organizer:
        subject, body = organizer_email(tournament, lists)
        queued.append(enqueue(db, tournament_id, organizer, subject, body, None, now, mailer_configured))
    tournament.closing_emails_queued_at = now.replace(tzinfo=None)
    db.flush()
    return queued


def _tournament_header(tournament: Tournament) -> str:
    return f"Torneo: {tournament.name}\nFecha: {tournament.date:%d/%m/%Y}\nLugar: {tournament.location}"


def _athlete_lines(registrations: list[Registration]) -> str:
    return "\n".join(
        f"- {r.athlete.name}: {r.category.name} ({DISCIPLINE_LABELS[r.category.discipline]})" for r in registrations
    )


def account_email(tournament: Tournament, account: Account, registrations: list[Registration]) -> tuple[str, str]:
    """Asunto y cuerpo para una cuenta: el torneo (nombre, fecha y lugar) y, por atleta, nombre, categoría y modalidad.
    Nunca CI, fecha de nacimiento ni peso."""
    greeting = f"Hola {account.name}," if account.name else "Hola,"
    body = (
        f"{greeting}\n\nSe cerraron las inscripciones. Estos son tus atletas inscritos:\n\n"
        f"{_tournament_header(tournament)}\n\n{_athlete_lines(registrations)}\n\n"
        "Si algo no coincide, comunícate con el organizador."
    )
    return f"Inscritos en {tournament.name}", body


def organizer_email(tournament: Tournament, lists: dict[Account, list[Registration]]) -> tuple[str, str]:
    """Asunto y cuerpo de la copia del organizador: la lista de cada cuenta, con su correo."""
    sections = [
        f"{account.name or 'Sin nombre'} <{account.email}>\n{_athlete_lines(registrations)}"
        for account, registrations in lists.items()
    ]
    body = f"Se cerraron las inscripciones.\n\n{_tournament_header(tournament)}\n\n" + "\n\n".join(sections)
    return f"Copia de los inscritos: {tournament.name}", body


def run_once(session_factory: Callable[[], Session], mailer: Mailer | None, now: datetime.datetime) -> None:
    """Una vuelta del vigilante: encola los torneos vencidos (un commit por torneo) y, con `mailer`, envía la bandeja."""
    with session_factory() as db:
        for tournament_id in due_tournament_ids(db, now):
            try:
                queue_closing_emails(db, tournament_id, now, mailer_configured=mailer is not None)
                db.commit()
            except Exception:
                db.rollback()
                logger.exception("No se pudieron armar los correos de cierre del torneo %s", tournament_id)
        if mailer is not None:
            send_pending(db, mailer, now)


async def watch(
    session_factory: Callable[[], Session],
    mailer_factory: Callable[[], Mailer | None] = mailer_from_env,
    interval: float = WATCH_INTERVAL_SECONDS,
) -> None:
    """La tarea del vigilante (se arranca en el `lifespan` de la app): `run_once` al arrancar y cada `interval` segundos,
    en un hilo para no frenar el loop. El error de una vuelta va al log y no la detiene."""
    while True:
        try:
            await asyncio.to_thread(run_once, session_factory, mailer_factory(), clock.utc_now())
        except Exception:
            logger.exception("Falló una vuelta del vigilante de correos de cierre")
        await asyncio.sleep(interval)
