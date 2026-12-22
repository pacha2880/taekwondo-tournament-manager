import datetime
import math
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

INT4_MAX = 2_147_483_647
Int4 = Annotated[int, Field(ge=-INT4_MAX - 1, le=INT4_MAX)]
Int4Id = Annotated[int, Field(ge=1, le=INT4_MAX)]


def name_up_to(max_length: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)]


def as_utc(value):
    return value.replace(tzinfo=datetime.timezone.utc) if isinstance(value, datetime.datetime) and value.tzinfo is None else value


StoredUtc = Annotated[AwareDatetime, BeforeValidator(as_utc)]


class OrmRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ErrorResponse(BaseModel):
    detail: str = Field(description="Mensaje del error, en español.", examples=["Club no encontrado"])


def no_repeats(message: str):
    def check(value: list | None) -> list | None:
        if value is not None and len(set(value)) != len(value):
            raise ValueError(message)
        return value

    return check


def max_decimals(places: int, message: str):
    def check(value: float | None) -> float | None:
        if value is not None and not (math.isfinite(value) and round(value, places) == value):
            raise ValueError(message)
        return value

    return check
