import re

import pytest

from app.api_docs import TAGS_METADATA
from app.main import app

FRAMEWORK_SCHEMAS = {"HTTPValidationError", "ValidationError"}


@pytest.fixture(scope="module")
def schema():
    return app.openapi()


def _operations(schema):
    for path, methods in schema["paths"].items():
        for method, operation in methods.items():
            yield method.upper(), path, operation


def test_only_the_api_and_health_are_documented_with_title_version_and_clean_operation_ids(schema):
    from app.version import __version__

    unexpected = [path for path in schema["paths"] if not path.startswith("/api/v1") and path != "/health"]
    ids = [operation["operationId"] for _, _, operation in _operations(schema)]

    assert unexpected == [], "en /docs solo aparecen la API y /health"
    assert schema["info"]["version"] == __version__
    assert "Autenticación" in schema["info"]["description"]
    assert len(ids) == len(set(ids))
    assert not [i for i in ids if re.search(r"api_v1|_get$|_post$|_patch$", i)]


def test_every_operation_is_documented(schema):
    """Resumen y descripción propios, un solo grupo declarado, y los errores (401 si pide token, 404 si tiene parámetro
    de ruta) con el esquema `ErrorResponse`."""
    declared = {tag["name"] for tag in TAGS_METADATA}
    assert all(tag["description"] for tag in TAGS_METADATA)

    for method, path, operation in _operations(schema):
        default_summary = operation["operationId"].replace("_", " ").title()
        assert operation.get("summary") not in (None, "", default_summary), f"{method} {path}: falta summary"
        assert operation.get("description"), f"{method} {path}: falta description"
        assert len(operation.get("tags", [])) == 1, f"{method} {path}: debe tener exactamente un grupo"
        assert operation["tags"][0] in declared, f"{method} {path}: grupo sin declarar en TAGS_METADATA"
        if operation.get("security"):
            assert "401" in operation["responses"], f"{method} {path}: requiere token pero no documenta el 401"
        if "{" in path:
            assert "404" in operation["responses"], f"{method} {path}: no documenta el 404"
        for code, response in operation["responses"].items():
            if code in {"400", "401", "404", "409"}:
                ref = response["content"]["application/json"]["schema"]["$ref"]
                assert ref.endswith("/ErrorResponse"), f"{method} {path} {code}"


def test_every_schema_field_and_enum_has_a_description(schema):
    schemas = schema["components"]["schemas"]
    undocumented_fields = [
        f"{name}.{field}"
        for name, definition in schemas.items()
        if name not in FRAMEWORK_SCHEMAS
        for field, spec in definition.get("properties", {}).items()
        if not (spec.get("description") or any("description" in option for option in spec.get("anyOf", [])))
    ]
    undocumented_enums = [name for name, definition in schemas.items() if "enum" in definition and not definition.get("description")]

    assert undocumented_fields == []
    assert undocumented_enums == []
