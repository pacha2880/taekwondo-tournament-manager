import datetime
import logging

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import config
from app.models import OutboxEmail, OutboxStatus
from app.services.access import lock_tournament_or_404
from app.services.mailer import Mailer, MailerAuthError, MailerUnavailableError

MAX_ATTEMPTS = 5
DAILY_LIMIT = 300

logger = logging.getLogger(__name__)


def list_outbox(db: Session, tournament_id: int) -> list[OutboxEmail]:
    return list(db.scalars(select(OutboxEmail).where(OutboxEmail.tournament_id == tournament_id).order_by(OutboxEmail.id)))


def retry_outbox(db: Session, tournament_id: int) -> list[OutboxEmail]:
    lock_tournament_or_404(db, tournament_id)
    if config.brevo_api_key() is None:
        raise HTTPException(409, "No hay clave de Brevo configurada")
    emails = list_outbox(db, tournament_id)
    for email in emails:
        if email.status in (OutboxStatus.HELD, OutboxStatus.FAILED):
            email.status = OutboxStatus.PENDING
            email.attempts = 0
            email.last_error = None
    return emails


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
            logger.error("Brevo rechazó la clave; el correo %s queda retenido: %s", email.id, error)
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
        logger.error("Un correo de cierre agotó sus intentos; el admin puede reintentarlo desde la bandeja")
