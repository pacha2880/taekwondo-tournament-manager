"""Verificador del ID token de Firebase y bajada de las claves de Google, sin salir a internet
(tabla «Cuentas con Firebase» de la 0.13.0: filas 5, 5b, 5c y 6)."""

import json

import jwt
import pytest
from fastapi import HTTPException

from app.services import firebase_auth
from app.services.firebase_auth import SigningKeysUnavailable, google_signing_key, is_firebase_token, verify_id_token
from tests.firebase_double import FirebaseDouble


@pytest.fixture(autouse=True)
def empty_cache(monkeypatch):
    monkeypatch.setattr(firebase_auth, "_keys", {})
    monkeypatch.setattr(firebase_auth, "_fetched_at", None)
    monkeypatch.setattr(firebase_auth, "_last_attempt", None)
    monkeypatch.setattr(firebase_auth, "_last_attempt_failed", False)


@pytest.fixture()
def clock_and_downloads(monkeypatch):
    """Reloj a mano y una «bajada» de claves que cuenta cuántas veces se hizo; `state["fail"]` la hace fallar."""
    state = {"now": 1000.0, "downloads": 0, "fail": False, "keys": {"kid-conocido": object()}}

    def download():
        state["downloads"] += 1
        if state["fail"]:
            raise SigningKeysUnavailable("sin red")
        return dict(state["keys"])

    monkeypatch.setattr(firebase_auth, "_now", lambda: state["now"])
    monkeypatch.setattr(firebase_auth, "_download_jwks", download)
    return state


def test_una_clave_conocida_se_baja_una_sola_vez_y_la_cache_vence(clock_and_downloads):
    for _ in range(5):
        assert google_signing_key("kid-conocido") is clock_and_downloads["keys"]["kid-conocido"]
    assert clock_and_downloads["downloads"] == 1

    # vence para no confiar para siempre en una clave retirada
    clock_and_downloads["keys"] = {"kid-nuevo": object()}
    clock_and_downloads["now"] += 4 * 3600

    with pytest.raises(KeyError):
        google_signing_key("kid-conocido")
    assert google_signing_key("kid-nuevo") is clock_and_downloads["keys"]["kid-nuevo"]


def test_un_kid_inventado_no_fuerza_una_bajada_por_request(clock_and_downloads):
    for _ in range(20):
        with pytest.raises(KeyError):
            google_signing_key("kid-inventado")
        clock_and_downloads["now"] += 1

    assert clock_and_downloads["downloads"] == 1
    clock_and_downloads["now"] += 60
    with pytest.raises(KeyError):
        google_signing_key("kid-inventado")
    assert clock_and_downloads["downloads"] == 2


def test_si_la_bajada_falla_sin_cache_es_503_sin_reintentar_en_cada_request_y_con_cache_se_usa_la_cache(clock_and_downloads):
    clock_and_downloads["fail"] = True

    for _ in range(5):
        with pytest.raises(SigningKeysUnavailable):
            google_signing_key("kid-conocido")
        clock_and_downloads["now"] += 1

    assert clock_and_downloads["downloads"] == 1
    clock_and_downloads["fail"] = False
    clock_and_downloads["now"] += 60
    assert google_signing_key("kid-conocido") is clock_and_downloads["keys"]["kid-conocido"]

    clock_and_downloads["fail"] = True
    clock_and_downloads["now"] += 61
    assert google_signing_key("kid-conocido") is clock_and_downloads["keys"]["kid-conocido"]
    with pytest.raises(SigningKeysUnavailable):
        google_signing_key("kid-nuevo")


class FakeResponse:
    def __init__(self, body, status=200):
        self.body, self.status = body, status

    def raise_for_status(self):
        if self.status >= 400:
            raise firebase_auth.httpx.HTTPStatusError("error", request=None, response=None)

    def json(self):
        return json.loads(self.body) if isinstance(self.body, str) else self.body


def test_el_jwks_de_google_se_lee_con_timeout_corto(monkeypatch):
    double = FirebaseDouble()
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(double.signing_key(double.kid)))
    jwk.update(kid=double.kid, alg="RS256", use="sig")
    seen = {}

    def fake_get(url, timeout):
        seen.update(url=url, timeout=timeout)
        return FakeResponse({"keys": [jwk]})

    monkeypatch.setattr(firebase_auth.httpx, "get", fake_get)

    keys = firebase_auth._download_jwks()

    assert seen["url"] == firebase_auth.GOOGLE_JWKS_URL and seen["timeout"] == firebase_auth.httpx.Timeout(3)
    assert keys[double.kid].public_numbers() == double.signing_key(double.kid).public_numbers()


def test_un_jwks_que_no_se_puede_bajar_o_no_sirve_es_claves_no_disponibles(monkeypatch):
    outcomes = {
        "http_500": FakeResponse("{}", status=500),
        "no_json": FakeResponse("no es json"),
        "sin_claves": FakeResponse({"keys": []}),
        "clave_rota": FakeResponse({"keys": [{"kid": "x"}]}),
        "red": firebase_auth.httpx.ConnectError("sin red"),
    }
    accepted = []
    for name, outcome in outcomes.items():

        def fake_get(url, timeout, outcome=outcome):
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        monkeypatch.setattr(firebase_auth.httpx, "get", fake_get)
        try:
            firebase_auth._download_jwks()
            accepted.append(name)
        except SigningKeysUnavailable:
            pass

    assert accepted == []


def test_is_firebase_token_solo_mira_el_encabezado():
    double = FirebaseDouble()
    now_claims = {"sub": "x"}

    assert is_firebase_token(double.id_token()) is True
    assert is_firebase_token(jwt.encode(now_claims, "secreto-de-prueba-0123456789abcdef", algorithm="HS256")) is False
    assert is_firebase_token(jwt.encode(now_claims, "secreto-de-prueba-0123456789abcdef", algorithm="HS256", headers={"kid": "x"})) is False
    assert is_firebase_token("esto-no-es-un-jwt") is False


def test_verify_id_token_devuelve_la_identidad_y_sin_correo_vuelve_como_no_verificado():
    double = FirebaseDouble()

    identity = verify_id_token(double.id_token(uid="uid-9", email="a@b.co", name="Ana"), double.project_id, double.signing_key)
    without_email = verify_id_token(double.id_token(email=None), double.project_id, double.signing_key)

    assert (identity.uid, identity.email, identity.email_verified, identity.name) == ("uid-9", "a@b.co", True, "Ana")
    assert without_email.email_verified is False


def test_verify_id_token_sin_project_id_o_sin_kid_es_401():
    double = FirebaseDouble()
    without_kid = jwt.encode({"sub": "x"}, double._private_key, algorithm="RS256")

    for token, project_id in [(double.id_token(), None), (double.id_token(), ""), (without_kid, double.project_id)]:
        with pytest.raises(HTTPException) as caught:
            verify_id_token(token, project_id, double.signing_key)
        assert (caught.value.status_code, caught.value.detail) == (401, "Token inválido")
