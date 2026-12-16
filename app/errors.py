import math

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def _non_finite_floats_as_text(value):
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {key: _non_finite_floats_as_text(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_non_finite_floats_as_text(item) for item in value]
    return value


def validation_error_with_json_safe_input(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": _non_finite_floats_as_text(jsonable_encoder(exc.errors()))})


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_error_with_json_safe_input)
