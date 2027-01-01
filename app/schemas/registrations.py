from pydantic import BaseModel, Field

from app.models import PoomsaeAbsence, WeighInStatus
from app.schemas.athletes import AthleteRead, PersonWeightKg
from app.schemas.base import Int4Id, OrmRead
from app.schemas.categories import CategoryRead


class RegistrantRead(OrmRead):
    __doc__ = (
        "Inscrito de una categoría, solo con datos públicos: sin CI, fecha de nacimiento ni peso (solo el estado del pesaje)."
    )

    athlete_id: int = Field(description="Id del atleta.")
    name: str = Field(description="Nombre del atleta.", examples=["Mateo Quispe Mamani"])
    club: str = Field(description="Nombre del club del atleta.", examples=["Dojang Central"])
    weigh_in_status: WeighInStatus = Field(
        description="Estado del pesaje de la inscripción, nunca los kilos. Mientras se decide un pesaje que no entró "
        "(`failed_first`, `second_allowed`) se muestra `pending`: en público solo se ve el resultado."
    )


class RegistrationBase(BaseModel):
    athlete_id: Int4Id = Field(description="Id del atleta que se inscribe. El atleta debe existir.")
    category_id: Int4Id = Field(description="Id de la categoría en la que se inscribe. La categoría debe existir.")


class RegistrationCreate(RegistrationBase):
    pass


class RegistrationRead(RegistrationBase, OrmRead):
    id: int = Field(description="Identificador de la inscripción.")
    athlete: AthleteRead = Field(description="Datos del atleta inscrito.")
    category: CategoryRead = Field(description="Datos de la categoría.")
    weigh_in_status: WeighInStatus = Field(description="Estado del pesaje de la inscripción.")
    poomsae_absence: PoomsaeAbsence | None = Field(
        description="Solo en poomsae: `no_show` (no se presentó) o `withdrawn` (se retiró), marcado por la mesa de control. "
        "Nulo si compite."
    )
    first_weight_kg: float | None = Field(description="Peso del primer pesaje en kg. `null` si todavía no se pesó.")
    second_weight_kg: float | None = Field(description="Peso del segundo pesaje en kg. `null` si no hubo segundo pesaje.")
    registered_by_account_id: int | None = Field(
        description="Cuenta que hizo la inscripción. `null` si la hizo el organizador."
    )


class RegistrationCategoryUpdate(BaseModel):
    category_id: Int4Id = Field(description="Id de la nueva categoría, del mismo torneo.")


class WeighInCreate(BaseModel):
    weight_kg: PersonWeightKg = Field(
        description="Peso medido en la balanza, en kilogramos, mayor que 0 y hasta 300, con un decimal como máximo.", examples=[48.3]
    )
