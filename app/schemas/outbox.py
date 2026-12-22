from pydantic import Field

from app.models import OutboxStatus
from app.schemas.base import OrmRead, StoredUtc


class OutboxEmailRead(OrmRead):
    id: int = Field(description="Identificador del correo.")
    tournament_id: int = Field(description="Torneo cuyo cierre de inscripciones lo generó.")
    account_id: int | None = Field(description="Cuenta destinataria. `null` en la copia del organizador.")
    to_email: str = Field(description="Destinatario.")
    subject: str = Field(description="Asunto.")
    body: str = Field(description="Cuerpo, en texto plano.")
    status: OutboxStatus = Field(description="Estado del envío.")
    attempts: int = Field(description="Intentos de envío con Brevo.")
    last_error: str | None = Field(description="Error del último intento fallido. `null` si no falló.")
    created_at: StoredUtc = Field(description="Cuándo se armó.")
    sent_at: StoredUtc | None = Field(description="Cuándo salió. `null` si no salió.")
