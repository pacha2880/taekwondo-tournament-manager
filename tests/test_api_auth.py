from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.auth import ALGORITHM, TOKEN_TTL, create_access_token
from app.config import secret_key
from app.main import app

PUBLIC_ENDPOINTS = {
    ("POST", "/api/v1/auth/login"),
    ("GET", "/api/v1/clubs"),
    ("GET", "/api/v1/clubs/{club_id}"),
    ("GET", "/api/v1/matches/{match_id}"),
    ("GET", "/api/v1/tournaments/{tournament_id}/podiums"),
    ("GET", "/api/v1/tournaments/{tournament_id}/ranking"),
}
# Públicos, pero con token de admin devuelven más (torneos en `draft`, inscritos antes del Pesaje).
OPTIONAL_TOKEN_ENDPOINTS = {
    ("GET", "/api/v1/tournaments"),
    ("GET", "/api/v1/tournaments/{tournament_id}"),
    ("GET", "/api/v1/tournaments/{tournament_id}/category-structure"),
    ("GET", "/api/v1/categories"),
    ("GET", "/api/v1/categories/{category_id}"),
    ("GET", "/api/v1/categories/{category_id}/bracket"),
    ("GET", "/api/v1/categories/{category_id}/registrants"),
    ("GET", "/api/v1/tournaments/{tournament_id}/exhibition-brackets"),
    ("GET", "/api/v1/exhibition-brackets/{bracket_id}"),
    ("GET", "/api/v1/tournaments/{tournament_id}/areas"),
    ("GET", "/api/v1/tournaments/{tournament_id}/live"),
    ("GET", "/api/v1/tournaments/{tournament_id}/live/stream"),
    ("GET", "/api/v1/areas/{area_id}/queue"),
    ("GET", "/api/v1/tournaments/{tournament_id}/athletes/{athlete_id}/matches"),
    ("GET", "/api/v1/tournaments/{tournament_id}/clubs/{club_id}/matches"),
}


def _token(secret=None, algorithm=ALGORITHM, **claims):
    now = datetime.now(timezone.utc)
    payload = {"sub": "admin", "iat": now, "exp": now + timedelta(hours=1), **claims}
    payload = {key: value for key, value in payload.items() if value is not None}
    return jwt.encode(payload, secret if secret is not None else secret_key(), algorithm=algorithm)


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


def _api_operations_by_protection():
    """(protegidos, opcionales, públicos): opcional es el que acepta token pero también `{}` (sin token)."""
    protected, optional, unprotected = set(), set(), set()
    for path, operations in app.openapi()["paths"].items():
        if not path.startswith("/api/v1"):
            continue
        for method, operation in operations.items():
            security = operation.get("security")
            group = unprotected if not security else optional if {} in security else protected
            group.add((method.upper(), path))
    return protected, optional, unprotected


def test_every_api_endpoint_requires_login_unless_explicitly_public_or_optional():
    protected, optional, unprotected = _api_operations_by_protection()

    assert ("POST", "/api/v1/clubs") in protected, "el inventario no está viendo las rutas de la API"
    assert unprotected == PUBLIC_ENDPOINTS
    assert optional == OPTIONAL_TOKEN_ENDPOINTS


def test_invalid_or_expired_token_on_an_optional_token_endpoint_is_401(anon_client):
    accepted = []
    for method, path in sorted(OPTIONAL_TOKEN_ENDPOINTS):
        url = path.format(tournament_id=1, category_id=1, bracket_id=1, area_id=1, athlete_id=1, club_id=1)
        resp = anon_client.request(method, url, headers=_bearer("esto-no-es-un-jwt"))
        if (resp.status_code, resp.json()["detail"]) != (401, "Token inválido"):
            accepted.append((method, path, resp.status_code))
    past = datetime.now(timezone.utc) - timedelta(hours=1)

    expired = anon_client.get("/api/v1/tournaments", headers=_bearer(_token(exp=past)))

    assert accepted == []
    assert expired.status_code == 401
    assert "venció" in expired.json()["detail"]


def test_login_returns_a_bearer_token_that_opens_protected_endpoints(anon_client):
    resp = anon_client.post("/api/v1/auth/login", data={"username": "admin", "password": "admin"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == int(TOKEN_TTL.total_seconds()) == 8 * 3600
    claims = jwt.decode(body["access_token"], secret_key(), algorithms=[ALGORITHM])
    assert claims["sub"] == "admin"
    assert claims["exp"] - claims["iat"] == body["expires_in"]
    assert jwt.decode(create_access_token("admin"), secret_key(), algorithms=[ALGORITHM])["sub"] == "admin"
    created = anon_client.post("/api/v1/clubs", json={"name": "Dojang Token"}, headers=_bearer(body["access_token"]))
    assert created.status_code == 201


def test_login_rejects_wrong_credentials(anon_client):
    for credentials in [{"username": "admin", "password": "incorrecta"}, {"username": "otro", "password": "admin"}]:
        resp = anon_client.post("/api/v1/auth/login", data=credentials)

        assert resp.status_code == 401
        assert resp.json()["detail"] == "Usuario o contraseña incorrectos"
        assert resp.headers["www-authenticate"] == "Bearer"


PROTECTED_SAMPLE = [
    ("post", "/api/v1/clubs"),
    ("post", "/api/v1/athletes"),
    ("patch", "/api/v1/athletes/1"),
    ("patch", "/api/v1/clubs/1"),
    ("post", "/api/v1/tournaments"),
    ("patch", "/api/v1/tournaments/1"),
    ("post", "/api/v1/registrations"),
    ("delete", "/api/v1/registrations/1"),
    ("post", "/api/v1/registrations/1/weigh-in"),
    ("post", "/api/v1/registrations/1/second-weigh-in"),
    ("post", "/api/v1/registrations/1/disqualify"),
    ("delete", "/api/v1/registrations/1/weigh-in"),
    ("post", "/api/v1/matches/1/rounds"),
    ("post", "/api/v1/matches/1/forfeit"),
    ("delete", "/api/v1/matches/1/forfeit"),
    ("get", "/api/v1/athletes"),
    ("get", "/api/v1/athletes/1"),
    ("get", "/api/v1/registrations"),
]


def test_protected_endpoints_reject_requests_without_a_token(anon_client):
    not_rejected = []
    for method, path in PROTECTED_SAMPLE:
        resp = anon_client.request(method, path)
        if (
            resp.status_code != 401
            or resp.headers.get("www-authenticate") != "Bearer"
            or "autenticado" not in resp.json()["detail"]
        ):
            not_rejected.append((method, path, resp.status_code))

    assert not_rejected == []


def test_bad_tokens_are_rejected_and_a_small_clock_skew_is_tolerated(anon_client):
    def get(token):
        return anon_client.get("/api/v1/athletes", headers=_bearer(token))

    now = datetime.now(timezone.utc)
    garbage = get("esto-no-es-un-jwt")
    expired = get(_token(exp=now - timedelta(hours=1)))
    unsigned = jwt.encode({"sub": "admin", "exp": now + timedelta(hours=1)}, key=None, algorithm="none")

    assert (garbage.status_code, garbage.json()["detail"]) == (401, "Token inválido")
    assert expired.status_code == 401
    assert "venció" in expired.json()["detail"]
    assert get(_token(secret="otra-clave-distinta-de-32-bytes-o-mas!!")).status_code == 401
    assert get(unsigned).status_code == 401
    assert get(jwt.encode({"sub": "admin"}, secret_key(), algorithm=ALGORITHM)).status_code == 401  # sin `exp`
    assert get(_token(sub="otro")).status_code == 401
    assert get(_token(iat=now + timedelta(seconds=10))).status_code == 200
