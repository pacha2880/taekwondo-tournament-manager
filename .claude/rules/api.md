---
paths:
  - "app/api/**"
  - "app/api_docs.py"
  - "app/schemas.py"
  - "tests/test_api_*.py"
---
# Endpoints de `/api/v1`

- **Permisos**: por defecto `dependencies=ADMIN_ONLY`. Si otro rol puede usarlo, la lista de `app/auth.py`
  (`CONTROL_TABLE`, `INSPECTOR`, `WEIGH_IN`, `AWARDS`, `CONTROL_TABLE_OR_AWARDS`, o una nueva con `require_roles(TeamRole.X, ...)`; el admin siempre
  pasa); si además guarda quién lo hizo, `username: str = Depends(require_...)`. Todo endpoint nuevo se suma a
  `PERMISSIONS` de `tests/permissions.py` (`test_every_endpoint_has_its_permissions_decided` falla si falta) y, si
  cambia lo que puede un rol, a la tabla de `docs/API.md`.
- **Auth**: una lectura pública a propósito va en
  `PUBLIC_ENDPOINTS` de `tests/test_api_auth.py`. Una lectura pública que con token devuelve más (torneos en
  `draft`, inscritos antes del Pesaje) usa `is_admin_request` + `openapi_extra=OPTIONAL_TOKEN` y va en
  `OPTIONAL_TOKEN_ENDPOINTS`; la regla de qué se oculta vive en `app/api/lifecycle.py`. **Nunca público un endpoint que devuelva fecha de
  nacimiento o peso** (hay menores); para mostrar inscritos sin token, `list_registrants` (nombre, club y estado del pesaje).
- **Docs** (`tests/test_api_docs.py` falla si falta algo):
  - `summary`, `description`, `tags=[TAG_...]` de `app/api_docs.py`.
  - `responses=errors({...}, auth=True/False)` con los errores reales (401 si pide token, 404 si tiene
    parámetro de ruta); el 422 de negocio se explica en la descripción, no en `errors()`.
  - Campo nuevo de `app/schemas.py`: `Field(description=...)` en la clase `*Base` (los de solo lectura,
    como `id` o `has_bracket`, en la `*Read`). Enum o modelo con descripción en `/docs`:
    `__doc__ = "..."` en español como primera línea de la clase (no docstring: el código no lleva docstrings).
  - `operationId` = nombre de la función, único entre routers.
- Textos de `/docs` (summary, descripciones, tags) y mensajes de `HTTPException` en español; rutas, campos y
  valores de enums en inglés. Los nombres de los tags (Torneos, Categorías, Atletas, Clubes, Inscripciones,
  Llaves, Combates, Autenticación, Sistema) son contrato: los usan generadores de clientes, no renombrarlos.
- Reglas de estado del torneo: en `app/api/lifecycle.py` (409), no repetidas en cada endpoint.
- Para inventariar rutas usar `app.openapi()["paths"]`: con FastAPI 0.141 los routers incluidos quedan
  anidados y `app.routes` no los lista.
