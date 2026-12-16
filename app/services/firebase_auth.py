import threading
import time
from collections.abc import Callable
from typing import Any, NamedTuple

import httpx
import jwt
from fastapi import HTTPException

from app.models import EMAIL_LENGTH, Account

GOOGLE_JWKS_URL = "https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com"
ISSUER_PREFIX = "https://securetoken.google.com/"
ALGORITHM = "RS256"
REQUIRED_CLAIMS = ["exp", "iat", "aud", "iss", "sub", "auth_time"]
CLOCK_SKEW_SECONDS = 30
JWKS_TIMEOUT_SECONDS = 3
JWKS_MIN_REFETCH_SECONDS = 60
JWKS_MAX_AGE_SECONDS = 3600
UID_LENGTH = Account.__table__.c.firebase_uid.type.length
NAME_LENGTH = Account.__table__.c.name.type.length

SigningKey = Callable[[str], Any]


class SigningKeysUnavailable(Exception):
    pass


class FirebaseIdentity(NamedTuple):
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
    return google_signing_key


def is_firebase_token(token: str) -> bool:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError:
        return False
    return header.get("alg") == ALGORITHM and bool(header.get("kid"))


def unauthorized(detail: str = "Token inválido") -> HTTPException:
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def _is_past_or_now(timestamp: Any, now: float) -> bool:
    return isinstance(timestamp, (int, float)) and not isinstance(timestamp, bool) and timestamp <= now + CLOCK_SKEW_SECONDS


def verify_id_token(
    token: str, project_id: str | None, signing_key: SigningKey = google_signing_key
) -> FirebaseIdentity:
    if not project_id:
        raise unauthorized()
    try:
        kid = jwt.get_unverified_header(token).get("kid")
    except jwt.PyJWTError:
        raise unauthorized() from None
    if not kid or not isinstance(kid, str):
        raise unauthorized()
    try:
        key = signing_key(kid)
    except KeyError:
        raise unauthorized() from None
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
        raise unauthorized("El token venció; inicia sesión de nuevo") from None
    except jwt.PyJWTError:
        raise unauthorized() from None

    uid = claims["sub"]
    if not isinstance(uid, str) or not uid or len(uid) > UID_LENGTH or not _is_past_or_now(claims["auth_time"], time.time()):
        raise unauthorized()
    email = claims.get("email")
    has_usable_email = isinstance(email, str) and 0 < len(email) <= EMAIL_LENGTH
    name = claims.get("name")
    return FirebaseIdentity(
        uid=uid,
        email=email if has_usable_email else "",
        email_verified=has_usable_email and claims.get("email_verified") is True,
        name=name[:NAME_LENGTH] if isinstance(name, str) and name else None,
    )
