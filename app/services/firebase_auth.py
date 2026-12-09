"""Verificación del ID token de Firebase (tabla «Cuentas con Firebase» de la 0.13.0 en docs/BACKLOG.md).

Con PyJWT + `cryptography` contra las claves públicas de Google (el JWKS de `securetoken@system.gserviceaccount.com`,
con la caché de `PyJWKClient`) y el id del proyecto (`FIREBASE_PROJECT_ID`): sin cuenta de servicio ni
`firebase-admin`. Los tests no salen a internet: `tests/firebase_double.py` firma tokens locales con los mismos claims y
entrega su clave pública, y entra solo con `app.dependency_overrides[get_signing_key]` desde los tests: nada en `app/`
importa `tests`.

El carril de cuentas cambia en `app/auth.py` `_user_of` e `is_admin_request` para que, con `is_firebase_token`, un token
`RS256` vaya a este verificador: un ID token de Firebase nunca da acceso a un endpoint del admin ni del equipo
(verificado `403`, inválido `401`).
"""

from collections.abc import Callable
from typing import Any, NamedTuple

GOOGLE_JWKS_URL = "https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com"
ISSUER_PREFIX = "https://securetoken.google.com/"

# Recibe el `kid` del encabezado y devuelve la clave pública con que se verifica la firma; `KeyError` si no la conoce.
SigningKey = Callable[[str], Any]


class FirebaseIdentity(NamedTuple):
    """Lo que la API usa de un ID token ya verificado."""

    uid: str
    email: str
    email_verified: bool
    name: str | None


def google_signing_key(kid: str) -> Any:
    """La clave pública de Google para ese `kid`, del JWKS. Baja el JWKS con timeout corto, lo refresca como mucho cada
    60 s y recuerda los `kid` rechazados (un `kid` inventado no fuerza una bajada por request). `KeyError` si Google no
    lo publica (`401`); si el JWKS no se puede bajar y no hay clave en caché, `503`: nunca se acepta sin verificar."""
    raise NotImplementedError("0.13.0: carril de cuentas")


def get_signing_key() -> SigningKey:
    """Dependencia de FastAPI con la que las rutas reciben `signing_key`; los tests la reemplazan por la del doble con
    `app.dependency_overrides`."""
    return google_signing_key


def is_firebase_token(token: str) -> bool:
    """Si el token, sin verificar, es de Firebase (`RS256` con `kid`) y no del login actual (`HS256`). Solo elige con qué
    se verifica: no prueba nada."""
    raise NotImplementedError("0.13.0: carril de cuentas")


def verify_id_token(
    token: str, project_id: str | None, signing_key: SigningKey = google_signing_key
) -> FirebaseIdentity:
    """Verifica con `algorithms=["RS256"]` fijo y `options={"require": ["exp", "iat", "aud", "iss", "sub",
    "auth_time"]}`: firma, `exp`, `iat` y `auth_time` (no en el futuro, con 30 s de margen), `aud` = `project_id`, `iss` =
    `ISSUER_PREFIX + project_id` y `sub` no vacío (el uid). Sin `project_id`, con un claim que falta o con cualquier
    falla, `401` «Token inválido»; vencido, «El token venció; inicia sesión de nuevo»; claves de Google inalcanzables,
    `503`. Un token válido sin `email` vuelve con `email_verified` falso (lo rechaza `require_account` con `403`)."""
    raise NotImplementedError("0.13.0: carril de cuentas")
