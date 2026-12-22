from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

from app.models import PoomsaeAbsence
from app.schemas.base import OrmRead, StoredUtc, max_decimals

check_four_decimals = max_decimals(4, "el puntaje tiene que ser un número finito con 4 decimales como máximo")
PoomsaeScoreValue = Annotated[float, Field(ge=0, le=10), AfterValidator(check_four_decimals)]


class PoomsaeScoreCreate(BaseModel):
    score: PoomsaeScoreValue = Field(
        description="Puntaje final del competidor, ya promediado por los pulsadores: de 0 a 10, con hasta 4 decimales. No "
        "puede repetir el de otro competidor de la categoría: va el que salió del desempate.",
        examples=[7.835],
    )


class PoomsaeAbsenceCreate(BaseModel):
    reason: PoomsaeAbsence = Field(description="`no_show` (no se presentó) o `withdrawn` (se retiró).", examples=["no_show"])


class PoomsaeAbsenceRead(BaseModel):
    registration_id: int = Field(description="Id de la inscripción.")
    reason: PoomsaeAbsence = Field(description="Por qué no compitió: `no_show` o `withdrawn`.")


class PoomsaeScoreRead(OrmRead):
    registration_id: int = Field(description="Id de la inscripción.")
    score: float = Field(description="Puntaje final, con hasta 4 decimales.", examples=[7.835])
    recorded_by: str = Field(description="Quién lo cargó (la carga original; las correcciones van en `corrections`).")
    recorded_at: StoredUtc = Field(
        description="Cuándo se cargó, en UTC. El plazo para corregir (`correction_window_minutes`) corre desde acá."
    )
    corrections: list["PoomsaeScoreCorrectionRead"] = Field(description="Correcciones de la inscripción, la más vieja primero.")


class PoomsaeScoreCorrectionCreate(BaseModel):
    score: PoomsaeScoreValue | None = Field(
        description="Puntaje corregido, con las mismas reglas que al cargar. `null` lo borra (lo cargado al competidor "
        "equivocado): la mesa lo puede volver a cargar.",
        examples=[7.9],
    )


class PoomsaeScoreCorrectionRead(OrmRead):
    corrected_by: str = Field(description="Usuario que corrigió.")
    corrected_at: StoredUtc = Field(description="Cuándo, en UTC.")
    previous_score: float = Field(description="El puntaje de justo antes de esta corrección.", examples=[7.835])


class PoomsaeRankingEntryRead(BaseModel):
    registration_id: int = Field(description="Id de la inscripción.")
    athlete_id: int = Field(description="Id del atleta.")
    name: str = Field(description="Nombre del atleta.", examples=["Mateo Quispe Mamani"])
    club_name: str = Field(description="Nombre del club del atleta.", examples=["Dojang Central"])
    score: float | None = Field(description="Puntaje final. Nulo mientras no se carga.", examples=[7.835])
    place: int | None = Field(description="Lugar por puntaje, de mayor a menor, desde 1. Nulo sin puntaje.", examples=[1])
    absence: PoomsaeAbsence | None = Field(
        description="`no_show` (no se presentó) o `withdrawn` (se retiró) si la mesa lo marcó ausente; va al final, sin "
        "puntaje ni lugar. Nulo si compite."
    )
