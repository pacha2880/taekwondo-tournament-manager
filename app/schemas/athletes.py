import datetime
import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, ValidationError, model_validator
from pydantic_core import InitErrorDetails

from app.models import Gender, Grade
from app.schemas.base import Int4Id, OrmRead, max_decimals, name_up_to
from app.schemas.clubs import ClubRead

AthleteName = name_up_to(120)
CI_REGEX = r"[0-9]{5,9}(?:-[0-9A-Z]{2})?"


def normalize_ci(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip().upper()
    if not value:
        return None
    if not re.fullmatch(CI_REGEX, value):
        raise ValueError("el CI debe tener de 5 a 9 dígitos y, si corresponde, un complemento (ej. 1234567-1A)")
    return value


NormalizedCi = Annotated[str | None, AfterValidator(normalize_ci)]
check_one_decimal = max_decimals(1, "el peso tiene que ser un número finito con un decimal como máximo")
WeightKg = Annotated[float, AfterValidator(check_one_decimal)]
MAX_PERSON_WEIGHT_KG = 300
PersonWeightKg = Annotated[float, Field(gt=0, le=MAX_PERSON_WEIGHT_KG), AfterValidator(check_one_decimal)]


HasNoCi = Annotated[
    bool | None,
    Field(
        default=None,
        exclude=True,
        description=(
            "Declara que el atleta no tiene CI. Guardar a un atleta sin CI lo exige en `true`; con un CI no puede ir en `true`. "
            "Si se omite o es `null`, es `false`. No se guarda ni vuelve en la respuesta: un atleta sin CI devuelve `ci` en `null`."
        ),
    ),
]


class CiDeclaration(BaseModel):
    ci: NormalizedCi = None
    has_no_ci: HasNoCi

    def problem(self, ci_can_be_missing: bool) -> str | None:
        if self.has_no_ci:
            return "si no tiene CI, deja el CI vacío" if self.ci else None
        is_unchanged = ci_can_be_missing and "ci" not in self.model_fields_set
        return None if self.ci or is_unchanged else "escribe el CI o marca que no tiene"


def require_ci_or_declaration(ci_can_be_missing: bool):
    def check(cls, sent, validate_fields):
        try:
            problem = CiDeclaration.model_validate(sent).problem(ci_can_be_missing)
        except ValidationError:
            return validate_fields(sent)
        if problem is None:
            return validate_fields(sent)
        errors = [InitErrorDetails(type="value_error", loc=("ci",), input=sent.get("ci"), ctx={"error": ValueError(problem)})]
        try:
            validate_fields(sent)
        except ValidationError as others:
            errors += [InitErrorDetails(**{key: error[key] for key in ("type", "loc", "input", "ctx") if key in error}) for error in others.errors()]
        fields = list(cls.model_fields)
        raise ValidationError.from_exception_data(cls.__name__, sorted(errors, key=lambda error: fields.index(error["loc"][0])))

    return model_validator(mode="wrap")(classmethod(check))


class NameAndCi(BaseModel):
    name: str = Field(max_length=120, description="Nombre completo del atleta.", examples=["Mateo Quispe Mamani"])
    ci: NormalizedCi = Field(
        default=None,
        description=(
            "Cédula de identidad: de 5 a 9 dígitos y, si corresponde, un complemento de 2 caracteres separado por guion; sin lugar de "
            "expedición. Se guarda sin espacios y en mayúsculas, y no puede repetirse. Hay niños que todavía no tienen: entonces se "
            "omite, o se envía `null` o texto vacío, junto con `has_no_ci` en `true` (la respuesta devuelve `null`)."
        ),
        examples=["1234567", "1234567-1A"],
        json_schema_extra={"pattern": f"^{CI_REGEX}$"},
    )


class NameAndCiOrDeclaration(NameAndCi):
    has_no_ci: HasNoCi


class SportsData(BaseModel):
    birth_date: datetime.date = Field(description="Fecha de nacimiento (`YYYY-MM-DD`).", examples=["2012-03-14"])
    gender: Gender = Field(description="Género del atleta. Debe coincidir con el de la categoría en que se inscribe.")
    grade: Grade = Field(description="Grado del atleta.", examples=["kup_6"])
    weight_kg: float = Field(description="Peso en kilogramos, con un decimal como máximo.", examples=[38.5])
    height_cm: int | None = Field(
        default=None,
        ge=50,
        le=250,
        description="Estatura en centímetros, opcional (de 50 a 250). No se usa para asignar categorías.",
        examples=[152],
    )
    club_id: Int4Id = Field(description="Id del club al que pertenece. El club debe existir.")


class AthleteBase(SportsData, NameAndCi):
    pass


class AthleteCreate(SportsData, NameAndCiOrDeclaration):
    name: AthleteName = Field(description="Nombre completo del atleta.", examples=["Mateo Quispe Mamani"])
    weight_kg: PersonWeightKg = Field(
        description="Peso en kilogramos, mayor que 0 y hasta 300, con un decimal como máximo.", examples=[38.5]
    )
    _check_ci = require_ci_or_declaration(ci_can_be_missing=False)


class AthleteUpdate(BaseModel):
    name: AthleteName | None = Field(default=None, description="Nuevo nombre. Si no se envía, no cambia.")
    ci: NormalizedCi = Field(
        default=None,
        description=(
            "Nuevo CI, con el mismo formato que al crear. Si no se envía, no cambia. Para borrarlo se envía `has_no_ci` en "
            "`true`, con `ci` en `null`, vacío o sin enviar; `null` o vacío sin esa declaración responde 422."
        ),
        json_schema_extra={"pattern": f"^{CI_REGEX}$"},
    )
    has_no_ci: HasNoCi
    birth_date: datetime.date | None = Field(
        default=None,
        description="Nueva fecha de nacimiento (`YYYY-MM-DD`). Si no se envía, no cambia. Ver las reglas con inscripciones en la operación.",
    )
    gender: Gender | None = Field(
        default=None,
        description="Nuevo género. Si no se envía, no cambia. Ver las reglas con inscripciones en la operación.",
    )
    grade: Grade | None = Field(
        default=None,
        description="Nuevo grado. Si no se envía, no cambia. Ver las reglas con inscripciones en la operación.",
    )
    weight_kg: PersonWeightKg | None = Field(
        default=None,
        description="Nuevo peso en kilogramos, mayor que 0 y hasta 300, con un decimal como máximo. Si no se envía, no cambia. Ver las reglas con inscripciones en la operación.",
    )
    height_cm: int | None = Field(
        default=None,
        ge=50,
        le=250,
        description="Nueva estatura en centímetros (de 50 a 250). Si no se envía, no cambia; `null` la borra.",
    )
    club_id: Int4Id | None = Field(
        default=None, description="Id del nuevo club, que debe existir. Si no se envía, no cambia."
    )
    _check_ci = require_ci_or_declaration(ci_can_be_missing=True)


class AthleteRead(AthleteBase, OrmRead):
    id: int = Field(description="Identificador del atleta.")
    club: ClubRead = Field(description="Club al que pertenece el atleta.")
    account_id: int | None = Field(description="Cuenta que maneja al atleta. `null` si no tiene cuenta.")


class MovedRegistration(BaseModel):
    registration_id: int = Field(description="Inscripción que pasó a otra categoría.")
    category_id: int = Field(description="Categoría nueva, la del mismo torneo donde ahora encaja el atleta.")


class AthleteSavedRead(AthleteRead):
    similar_athlete_ids: list[int] = Field(
        description="Ids de atletas parecidos (mismo nombre sin tildes ni mayúsculas y misma fecha de nacimiento). "
        "Es solo un aviso: el atleta se guardó igual."
    )
    moved_registrations: list[MovedRegistration] = Field(
        default_factory=list,
        description="Inscripciones que pasaron solas a la categoría donde el atleta ahora encaja (pesaje vuelto a "
        "`pending` y sin pesos). Vacío si el cambio no sacó al atleta de ninguna.",
    )
    withdrawn_category_ids: list[int] = Field(
        default_factory=list,
        description="Categorías de las que se lo retiró porque no encaja en ninguna otra del torneo.",
    )


class AthleteAccountLink(BaseModel):
    account_id: Int4Id = Field(description="Id de la cuenta a la que se vincula el atleta. La cuenta debe existir.")
