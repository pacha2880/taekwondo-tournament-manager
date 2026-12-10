"""Verificación del ID token de Firebase (tabla «Cuentas con Firebase» de la 0.13.0 en docs/BACKLOG.md).

Con PyJWT + `cryptography` contra las claves públicas de Google (el JWKS de `securetoken@system.gserviceaccount.com`)
y el id del proyecto (`FIREBASE_PROJECT_ID`): sin cuenta de servicio ni `firebase-admin`. Los tests no salen a internet:
`tests/firebase_double.py` firma tokens locales con los mismos claims y entrega su clave pública, y entra solo con
`app.dependency_overrides[get_signing_key]` desde los tests: nada en `app/` importa `tests`.

`app/auth.py` (`_user_of`, `is_admin_request`) manda un token `RS256` con `kid` a este verificador: un ID token de
Firebase nunca da acceso a un endpoint del admin ni del equipo (verificado `403`, inválido `401`).
"""

import threading
import time
from collections.abc import Callable
from typing import Any, NamedTuple

import httpx
import jwt
from fastapi import HTTPException

from app.models import EMAIL_LENGTH

GOOGLE_JWKS_URL = "https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com"
ISSUER_PREFIX = "https://securetoken.google.com/"
ALGORITHM = "RS256"
REQUIRED_CLAIMS = ["exp", "iat", "aud", "iss", "sub", "auth_time"]
# Mismo margen de reloj que el login actual (`app/auth.py`); no se importa de ahí porque `auth.py` importa este módulo.
CLOCK_SKEW_SECONDS = 30
JWKS_TIMEOUT_SECONDS = 3
JWKS_MIN_REFETCH_SECONDS = 60  # un `kid` inventado no puede forzar una bajada por request
JWKS_MAX_AGE_SECONDS = 3600  # una clave retirada por Google no se acepta para siempre
UID_LENGTH = 128  # `Account.firebase_uid`
NAME_LENGTH = 120  # `Account.name`

# Recibe el `kid` del encabezado y devuelve la clave pública con que se verifica la firma; `KeyError` si no la conoce y
# `SigningKeysUnavailable` si no pudo conseguir las claves de Google.
SigningKey = Callable[[str], Any]


class SigningKeysUnavailable(Exception):
    """No se pudieron bajar las claves de Google y no hay una en caché para ese `kid`: `503`, nunca se acepta sin firma."""


class FirebaseIdentity(NamedTuple):
    """Lo que la API usa de un ID token ya verificado."""

    uid: str
    email: str
    email_verified: bool
    name: str | None


_lock = threading.Lock()
_keys: dict[str, Any] = {}
_fetched_at: float | None = None
_last_attempt: float | None = None
_last_attempt_failed = False


def _now() -> float:
    return time.monotonic()


def _download_jwks() -> dict[str, Any]:
    try:
        response = httpx.get(GOOGLE_JWKS_URL, timeout=httpx.Timeout(JWKS_TIMEOUT_SECONDS))
        response.raise_for_status()
        keys = {jwk["kid"]: jwt.PyJWK(jwk).key for jwk in response.json()["keys"]}
    except (httpx.HTTPError, ValueError, KeyError, TypeError, jwt.PyJWTError) as exc:
        raise SigningKeysUnavailable(f"no se pudo leer el JWKS de Google: {exc!r}") from exc
    if not keys:
        raise SigningKeysUnavailable("el JWKS de Google no trae claves")
    return keys


def google_signing_key(kid: str) -> Any:
    """La clave pública de Google para ese `kid`, del JWKS en caché. Solo baja el JWKS si no está en caché o venció, con
    timeout corto y como mucho cada 60 s (un `kid` inventado cae en `KeyError` sin una bajada por request: el intervalo
    mínimo hace de caché de rechazados). `KeyError` si Google no lo publica (`401`); si el JWKS no se puede bajar y no
    hay clave en caché, `SigningKeysUnavailable` (`503`)."""
    global _keys, _fetched_at, _last_attempt, _last_attempt_failed
    now = _now()
    if _fetched_at is not None and now - _fetched_at < JWKS_MAX_AGE_SECONDS and kid in _keys:
        return _keys[kid]
    with _lock:
        now = _now()
        if _last_attempt is None or now - _last_attempt >= JWKS_MIN_REFETCH_SECONDS:
            _last_attempt = now
            try:
                _keys, _fetched_at, _last_attempt_failed = _download_jwks(), now, False
            except SigningKeysUnavailable:
                _last_attempt_failed = True
        fresh = _fetched_at is not None and now - _fetched_at < JWKS_MAX_AGE_SECONDS
        if kid in _keys and fresh:
            return _keys[kid]
        if _last_attempt_failed:
            raise SigningKeysUnavailable("claves de Google no disponibles")
        raise KeyError(kid)


def get_signing_key() -> SigningKey:
    """Dependencia de FastAPI con la que las rutas reciben `signing_key`; los tests la reemplazan por la del doble con
    `app.dependency_overrides`."""
    return google_signing_key


def is_firebase_token(token: str) -> bool:
    """Si el token, sin verificar, es de Firebase (`RS256` con `kid`) y no del login actual (`HS256`). Solo elige con qué
    se verifica: no prueba nada."""
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError:
        return False
    return header.get("alg") == ALGORITHM and bool(header.get("kid"))


def _invalid_token() -> HTTPException:
    return HTTPException(status_code=401, detail="Token inválido", headers={"WWW-Authenticate": "Bearer"})


def _is_past_or_now(timestamp: Any, now: float) -> bool:
    return isinstance(timestamp, (int, float)) and not isinstance(timestamp, bool) and timestamp <= now + CLOCK_SKEW_SECONDS


def verify_id_token(
    token: str, project_id: str | None, signing_key: SigningKey = google_signing_key
) -> FirebaseIdentity:
    """Verifica con `algorithms=["RS256"]` fijo y `options={"require": ["exp", "iat", "aud", "iss", "sub",
    "auth_time"]}`: firma, `exp`, `iat` y `auth_time` (no en el futuro, con 30 s de margen), `aud` = `project_id`, `iss` =
    `ISSUER_PREFIX + project_id` y `sub` no vacío (el uid). Sin `project_id`, con un claim que falta o con cualquier
    falla, `401` «Token inválido»; vencido, «El token venció; inicia sesión de nuevo»; claves de Google inalcanzables,
    `503`. Un token válido sin `email` vuelve con `email_verified` falso (lo rechaza `require_account` con `403`)."""
    if not project_id:
        raise _invalid_token()
    try:
        kid = jwt.get_unverified_header(token).get("kid")
    except jwt.PyJWTError:
        raise _invalid_token() from None
    if not kid or not isinstance(kid, str):
        raise _invalid_token()
    try:
        key = signing_key(kid)
    except KeyError:
        raise _invalid_token() from None
    except SigningKeysUnavailable:
        raise HTTPException(status_code=503, detail="No se pudo verificar la sesión; intenta de nuevo") from None
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=[ALGORITHM],
            audience=project_id,
            issuer=ISSUER_PREFIX + project_id,
            options={"require": REQUIRED_CLAIMS},
            leeway=CLOCK_SKEW_SECONDS,
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=401, detail="El token venció; inicia sesión de nuevo", headers={"WWW-Authenticate": "Bearer"}
        ) from None
    except jwt.PyJWTError:
        raise _invalid_token() from None

    uid = claims["sub"]
    if not isinstance(uid, str) or not uid or len(uid) > UID_LENGTH or not _is_past_or_now(claims["auth_time"], time.time()):
        raise _invalid_token()
    email = claims.get("email")
    has_usable_email = isinstance(email, str) and 0 < len(email) <= EMAIL_LENGTH
    name = claims.get("name")
    return FirebaseIdentity(
        uid=uid,
        email=email if has_usable_email else "",
        email_verified=has_usable_email and claims.get("email_verified") is True,
        name=name[:NAME_LENGTH] if isinstance(name, str) and name else None,
    )
