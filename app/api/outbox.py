"""Bandeja de correos de un torneo, para el admin (tabla «Correo al vencer la fecha límite» de la 0.13.0 en
docs/BACKLOG.md)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.tournaments import get_tournament_or_404, lock_tournament_or_404
from app.api_docs import TAG_TOURNAMENTS, errors
from app.auth import ADMIN_ONLY
from app.config import brevo_api_key
from app.database import get_db
from app.models import OutboxEmail, OutboxStatus
from app.schemas import Int4, OutboxEmailRead

router = APIRouter(prefix="/api/v1/tournaments", tags=[TAG_TOURNAMENTS], dependencies=ADMIN_ONLY)


def _outbox(db: Session, tournament_id: int) -> list[OutboxEmail]:
    return list(db.scalars(select(OutboxEmail).where(OutboxEmail.tournament_id == tournament_id).order_by(OutboxEmail.id)))


@router.get(
    "/{tournament_id}/outbox",
    response_model=list[OutboxEmailRead],
    summary="Ver la bandeja de correos de un torneo",
    description="Los correos de cierre de inscripciones del torneo (uno por cuenta con atletas inscritos y la copia del "
    "organizador), por id, con destinatario, asunto, cuerpo, estado (`pending`, `sent`, `failed`, `held`), intentos, "
    "`sent_at` y `last_error`. Sin la clave de Brevo en el servidor quedan `held`, sin enviarse. Solo admin.",
    responses=errors({404: "El torneo no existe."}, auth=True),
)
def list_outbox(tournament_id: Int4, db: Session = Depends(get_db)):
    get_tournament_or_404(db, tournament_id)
    return _outbox(db, tournament_id)


@router.post(
    "/{tournament_id}/outbox/retry",
    response_model=list[OutboxEmailRead],
    summary="Reintentar los correos retenidos o fallidos",
    description="Vuelve a `pending` (con `attempts` en 0 y sin `last_error`) los correos `held` y `failed` del torneo; "
    "el vigilante los envía en su vuelta siguiente (como mucho un minuto). Los `sent` no cambian. Responde con la "
    "bandeja completa. Solo admin.",
    responses=errors(
        {404: "El torneo no existe.", 409: "No hay clave de Brevo configurada en el servidor."}, auth=True
    ),
)
def retry_outbox(tournament_id: Int4, db: Session = Depends(get_db)):
    lock_tournament_or_404(db, tournament_id)
    if brevo_api_key() is None:
        raise HTTPException(status_code=409, detail="No hay clave de Brevo configurada")
    emails = _outbox(db, tournament_id)
    for email in emails:
        if email.status in (OutboxStatus.HELD, OutboxStatus.FAILED):
            email.status = OutboxStatus.PENDING
            email.attempts = 0
            email.last_error = None
    db.commit()
    return emails
