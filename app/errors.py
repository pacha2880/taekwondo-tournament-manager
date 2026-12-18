import math
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

WHOLE_NUMBER = "Tiene que ser un número entero"
NUMBER = "Tiene que ser un número"
TRUE_OR_FALSE = "Tiene que ser true o false"
JSON_OBJECT = "Tiene que ser un objeto JSON"
DATE = "Tiene que ser una fecha AAAA-MM-DD"
DATE_TIME = "Tiene que ser una fecha y hora ISO 8601"
ONE_OF = "Tiene que ser uno de: {expected}"

SPANISH_VALIDATION_MESSAGES = {
    "missing": "Falta este campo",
    "extra_forbidden": "Este campo no existe",
    "json_invalid": "El cuerpo no es un JSON válido",
    "less_than_equal": "Tiene que ser {le} o menos",
    "less_than": "Tiene que ser menor que {lt}",
    "greater_than_equal": "Tiene que ser {ge} o más",
    "greater_than": "Tiene que ser mayor que {gt}",
    "string_too_long": "Puede tener hasta {max_length} caracteres",
    "string_too_short": "Tiene que tener al menos {min_length} caracteres",
    "too_long": "Puede tener hasta {max_length} elementos",
    "too_short": "Tiene que tener al menos {min_length} elementos",
    "string_pattern_mismatch": "No tiene el formato esperado",
    "enum": ONE_OF,
    "literal_error": ONE_OF,
    "int_from_float": WHOLE_NUMBER,
    "int_parsing": WHOLE_NUMBER,
    "int_type": WHOLE_NUMBER,
    "float_parsing": NUMBER,
    "float_type": NUMBER,
    "finite_number": NUMBER,
    "bool_parsing": TRUE_OR_FALSE,
    "bool_type": TRUE_OR_FALSE,
    "string_type": "Tiene que ser un texto",
    "list_type": "Tiene que ser una lista",
    "model_attributes_type": JSON_OBJECT,
    "dict_type": JSON_OBJECT,
    "date_parsing": DATE,
    "date_from_datetime_parsing": DATE,
    "date_from_datetime_inexact": DATE,
    "date_type": DATE,
    "datetime_parsing": DATE_TIME,
    "datetime_from_date_parsing": DATE_TIME,
    "datetime_type": DATE_TIME,
    "timezone_aware": "Tiene que llevar zona horaria (por ejemplo Z o -04:00)",
    "timezone_naive": "No tiene que llevar zona horaria",
}
SPANISH_MESSAGES_WHEN_THE_MINIMUM_IS_ONE = {
    "string_too_short": "No puede quedar vacío",
    "too_short": "Tiene que tener al menos un elemento",
}
MISSING_BODY = "Falta el cuerpo de la petición"
NO_SUCH_ROUTE = "No existe esa ruta"
METHOD_NOT_ACCEPTED = "Esta ruta no acepta {method}; acepta {allowed}"


def _non_finite_floats_as_text(value):
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {key: _non_finite_floats_as_text(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_non_finite_floats_as_text(item) for item in value]
    return value


def _as_shown(value):
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        return value.replace("' or '", "' o '")
    return value


def _starting_with_capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def spanish_message(error: dict) -> str:
    kind = error["type"]
    context = error.get("ctx") or {}
    if kind == "value_error" and "error" in context:
        return _starting_with_capital(str(context["error"]))
    if kind == "missing" and tuple(error.get("loc", ())) == ("body",):
        return MISSING_BODY
    if context.get("min_length") == 1 and kind in SPANISH_MESSAGES_WHEN_THE_MINIMUM_IS_ONE:
        return SPANISH_MESSAGES_WHEN_THE_MINIMUM_IS_ONE[kind]
    template = SPANISH_VALIDATION_MESSAGES.get(kind)
    if template is None:
        return error["msg"]
    try:
        return template.format(**{key: _as_shown(item) for key, item in context.items()})
    except (KeyError, IndexError):
        return error["msg"]


def validation_error_with_json_safe_input(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [{**error, "msg": spanish_message(error)} for error in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": _non_finite_floats_as_text(jsonable_encoder(errors))})


def _still_has_the_default_english_text(exc: StarletteHTTPException) -> bool:
    return exc.detail == HTTPStatus(exc.status_code).phrase


def _routing_message(request: Request, exc: StarletteHTTPException) -> str | None:
    if exc.status_code == 404:
        return NO_SUCH_ROUTE
    if exc.status_code == 405:
        allowed = (exc.headers or {}).get("Allow", "")
        return METHOD_NOT_ACCEPTED.format(method=request.method, allowed=allowed)
    return None


async def routing_errors_in_spanish(request: Request, exc: StarletteHTTPException):
    message = _routing_message(request, exc) if _still_has_the_default_english_text(exc) else None
    if message is not None:
        exc = StarletteHTTPException(exc.status_code, detail=message, headers=exc.headers)
    return await http_exception_handler(request, exc)


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_error_with_json_safe_input)
    app.add_exception_handler(StarletteHTTPException, routing_errors_in_spanish)
