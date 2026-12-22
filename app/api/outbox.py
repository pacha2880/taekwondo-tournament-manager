from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api_docs import TAG_TOURNAMENTS, errors
from app.auth import ADMIN_ONLY
from app.database import get_db
from app.models import Tournament
from app.schemas.base import Int4
from app.schemas.outbox import OutboxEmailRead
from app.services import outbox
from app.services.access import get_or_404

router = APIRouter(prefix="/api/v1/tournaments", tags=[TAG_TOURNAMENTS], dependencies=ADMIN_ONLY)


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
    return outbox.list_outbox(db, get_or_404(db, Tournament, tournament_id).id)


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
    emails = outbox.retry_outbox(db, tournament_id)
    db.commit()
    return emails
