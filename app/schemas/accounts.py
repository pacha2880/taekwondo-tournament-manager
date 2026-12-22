from pydantic import BaseModel, ConfigDict, Field

from app.models import EMAIL_LENGTH
from app.schemas.base import OrmRead


class AccountRead(OrmRead):
    id: int = Field(description="Identificador de la cuenta.")
    email: str = Field(max_length=EMAIL_LENGTH, description="Correo de la cuenta, tal como lo da Firebase.")
    name: str | None = Field(description="Nombre que dio la cuenta en Firebase. `null` si no dio ninguno.")
    is_active: bool = Field(description="`false` si el admin la desactivó (no se borran cuentas).")


class AccountUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool = Field(description="`false` desactiva la cuenta: su token deja de servir. `true` la reactiva.")
