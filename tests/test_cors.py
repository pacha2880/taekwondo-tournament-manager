import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import check_production_settings
from app.cors import add_cors, parse_origins
from app.main import app

ALLOWED = "https://frontend-amigo.example"
OTHER = "https://sitio-ajeno.example"


def _client(origins):
    app = FastAPI()

    @app.get("/ping")
    def ping():
        return {"ok": True}

    add_cors(app, origins)
    return TestClient(app)


def test_parse_origins():
    assert parse_origins("") == parse_origins("   ") == []
    assert parse_origins("https://a.example") == ["https://a.example"]
    assert parse_origins("https://a.example, https://b.example ,,") == ["https://a.example", "https://b.example"]
    assert parse_origins("https://a.example/") == ["https://a.example"]


def test_only_a_configured_origin_gets_cors_headers():
    allowed = _client([ALLOWED]).get("/ping", headers={"Origin": ALLOWED})
    other = _client([ALLOWED]).get("/ping", headers={"Origin": OTHER})
    without_configured_origins = _client([]).get("/ping", headers={"Origin": ALLOWED})

    assert allowed.headers["access-control-allow-origin"] == ALLOWED
    assert "access-control-allow-credentials" not in allowed.headers
    assert "etag" in allowed.headers["access-control-expose-headers"].lower()
    assert "access-control-allow-origin" not in other.headers
    assert "access-control-allow-origin" not in without_configured_origins.headers


def test_preflight_allows_the_api_methods_and_headers_only_from_the_configured_origin():
    client = _client([ALLOWED])

    def preflight(origin, method, request_headers=None):
        headers = {"Origin": origin, "Access-Control-Request-Method": method}
        if request_headers:
            headers["Access-Control-Request-Headers"] = request_headers
        return client.options("/ping", headers=headers)

    allowed = preflight(ALLOWED, "PATCH", "authorization,content-type,If-None-Match")
    api_methods = sorted({m.upper() for ops in app.openapi()["paths"].values() for m in ops})
    refused_methods = [
        m for m in api_methods
        if (resp := preflight(ALLOWED, m)).status_code != 200 or m not in resp.headers["access-control-allow-methods"]
    ]
    other = preflight(OTHER, "POST")

    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == ALLOWED
    assert "PATCH" in allowed.headers["access-control-allow-methods"]
    assert "authorization" in allowed.headers["access-control-allow-headers"].lower()
    assert "if-none-match" in allowed.headers["access-control-allow-headers"].lower()
    assert refused_methods == []
    assert other.status_code == 400
    assert "access-control-allow-origin" not in other.headers


def test_only_production_refuses_a_wildcard_origin():
    deployed = {"SECRET_KEY": "clave-larga-aleatoria-de-32-bytes", "ADMIN_PASSWORD": "otra-clave"}

    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        check_production_settings({**deployed, "APP_ENV": "production", "CORS_ORIGINS": f"{ALLOWED}, *"})
    check_production_settings({**deployed, "APP_ENV": "production", "CORS_ORIGINS": f"{ALLOWED},http://localhost:5173"})
    check_production_settings({**deployed, "APP_ENV": "staging", "CORS_ORIGINS": "*"})
    check_production_settings({"CORS_ORIGINS": "*"})
