"""Tabla «Cuentas con Firebase» de la 0.13.0 (docs/BACKLOG.md): un test por fila."""

import time

import jwt
import pytest

from app.services.firebase_auth import SigningKeysUnavailable, get_signing_key
from app.main import app
from app.auth import create_access_token
from app.services import accounts
from tests.account_scene import ACCOUNT, create_my_athlete
from tests.firebase_double import FirebaseDouble

INVALID = "Token inválido"


def test_caso_1_el_primer_login_crea_la_cuenta(anon_client, account_headers):
    resp = anon_client.get(ACCOUNT, headers=account_headers("uid-1", email="ana@example.com", name="Ana"))

    assert resp.status_code == 200
    assert resp.json() == {"id": resp.json()["id"], "email": "ana@example.com", "name": "Ana", "is_active": True}


def test_caso_2_el_mismo_uid_es_la_misma_cuenta_y_sus_datos_se_actualizan(anon_client, client, account_headers):
    first = anon_client.get(ACCOUNT, headers=account_headers("uid-1", email="ana@example.com", name="Ana")).json()

    second = anon_client.get(ACCOUNT, headers=account_headers("uid-1", email="ana.nueva@example.com", name="Ana María"))

    assert second.json() == {**first, "email": "ana.nueva@example.com", "name": "Ana María"}
    assert anon_client.get(f"{ACCOUNT}/athletes", headers=account_headers("uid-1")).status_code == 200
    assert len(client.get("/api/v1/accounts").json()) == 1


def test_caso_3_dos_primeros_requests_a_la_vez_dejan_una_sola_cuenta(anon_client, client, account_headers, monkeypatch):
    """La carrera se simula: el request B no ve la cuenta que el A ya creó, intenta crearla y choca con `firebase_uid`."""
    created = anon_client.get(ACCOUNT, headers=account_headers("uid-1")).json()
    real_lookup = accounts._account_by_uid
    calls = []

    def lookup_that_misses_once(db, uid):
        calls.append(uid)
        return None if len(calls) == 1 else real_lookup(db, uid)

    monkeypatch.setattr(accounts, "_account_by_uid", lookup_that_misses_once)

    resp = anon_client.get(ACCOUNT, headers=account_headers("uid-1"))

    assert resp.status_code == 200
    assert resp.json()["id"] == created["id"]
    assert len(client.get("/api/v1/accounts").json()) == 1


def test_caso_4_token_vencido(anon_client, account_headers):
    resp = anon_client.get(ACCOUNT, headers=account_headers(exp=int(time.time()) - 3600, iat=int(time.time()) - 7200))

    assert resp.status_code == 401
    assert resp.json()["detail"] == "El token venció; inicia sesión de nuevo"


def _someone_elses_key_token(firebase):
    return FirebaseDouble(project_id=firebase.project_id, kid=firebase.kid).id_token()


@pytest.mark.parametrize(
    "claims",
    [
        {"aud": "otro-proyecto"},
        {"iss": "https://securetoken.google.com/otro-proyecto"},
        {"sub": ""},
        {"iat": int(time.time()) + 3600},
        {"auth_time": int(time.time()) + 3600},
        {"exp": None},
        {"iat": None},
        {"aud": None},
        {"iss": None},
        {"sub": None},
        {"auth_time": None},
    ],
    ids=lambda claims: ",".join(f"{k}={v}" for k, v in claims.items()),
)
def test_caso_5_un_claim_malo_o_ausente_es_token_invalido(anon_client, firebase, claims):
    token = firebase.id_token(**claims)

    resp = anon_client.get(ACCOUNT, headers={"Authorization": f"Bearer {token}"})

    assert (resp.status_code, resp.json()["detail"]) == (401, INVALID)


def test_caso_5_firma_de_una_clave_que_no_es_de_google(anon_client, firebase):
    resp = anon_client.get(ACCOUNT, headers={"Authorization": f"Bearer {_someone_elses_key_token(firebase)}"})

    assert (resp.status_code, resp.json()["detail"]) == (401, INVALID)


@pytest.mark.parametrize("algorithm", ["HS256", "none"])
def test_caso_5_el_algoritmo_no_es_el_del_encabezado(anon_client, firebase, algorithm):
    """La lista de algoritmos es fija (`RS256`): ni un token `HS256` firmado con la clave pública como secreto ni uno `none` pasan."""
    now = int(time.time())
    claims = {
        "iss": f"https://securetoken.google.com/{firebase.project_id}", "aud": firebase.project_id, "sub": "uid-1",
        "iat": now, "exp": now + 3600, "auth_time": now, "email": "ana@example.com", "email_verified": True,
    }
    secret = None if algorithm == "none" else "clave-cualquiera-de-32-bytes-o-mas-0123"
    token = jwt.encode(claims, secret, algorithm=algorithm, headers={"kid": firebase.kid})

    resp = anon_client.get(ACCOUNT, headers={"Authorization": f"Bearer {token}"})

    assert (resp.status_code, resp.json()["detail"]) == (401, INVALID)


def test_caso_5b_kid_que_google_no_publica(anon_client, account_headers):
    resp = anon_client.get(ACCOUNT, headers=account_headers(kid="clave-inventada"))

    assert (resp.status_code, resp.json()["detail"]) == (401, INVALID)


def test_caso_5c_sin_poder_bajar_las_claves_de_google_es_503(anon_client, account_headers):
    def unreachable(kid):
        raise SigningKeysUnavailable("sin red")

    app.dependency_overrides[get_signing_key] = lambda: unreachable

    resp = anon_client.get(ACCOUNT, headers=account_headers())

    assert resp.status_code == 503
    assert resp.json()["detail"] == "No se pudo verificar la sesión; intenta de nuevo"


def test_caso_6_sin_project_id_un_token_de_firebase_es_invalido_y_el_login_sigue(anon_client, account_headers, monkeypatch):
    headers = account_headers()
    monkeypatch.delenv("FIREBASE_PROJECT_ID")

    resp = anon_client.get(ACCOUNT, headers=headers)

    assert (resp.status_code, resp.json()["detail"]) == (401, INVALID)
    login = anon_client.post("/api/v1/auth/login", data={"username": "admin", "password": "admin"})
    assert login.status_code == 200


@pytest.mark.parametrize("claims", [{"email_verified": False}, {"email": None}], ids=["sin_verificar", "sin_correo"])
def test_caso_7_correo_sin_verificar_o_ausente_es_403_y_no_crea_cuenta(anon_client, client, account_headers, claims):
    resp = anon_client.get(ACCOUNT, headers=account_headers(**claims))

    assert (resp.status_code, resp.json()["detail"]) == (403, "Verifica tu correo para continuar")
    assert client.get("/api/v1/accounts").json() == []


def test_caso_8_una_cuenta_desactivada_da_401_en_su_proximo_request(anon_client, client, account_headers):
    headers = account_headers()
    account_id = anon_client.get(ACCOUNT, headers=headers).json()["id"]
    assert client.patch(f"/api/v1/accounts/{account_id}", json={"is_active": False}).status_code == 200

    resp = anon_client.get(f"{ACCOUNT}/athletes", headers=headers)

    assert (resp.status_code, resp.json()["detail"]) == (401, INVALID)


def test_caso_9_el_login_del_admin_y_del_equipo_sigue_igual_y_no_sirve_en_account(anon_client, client):
    client.post("/api/v1/team-users", json={"username": "mesa", "password": "clave-de-prueba", "roles": ["control_table"]})
    for token in (create_access_token("admin"), create_access_token("mesa", team=True)):
        resp = anon_client.get(ACCOUNT, headers={"Authorization": f"Bearer {token}"})

        assert (resp.status_code, resp.json()["detail"]) == (403, "Esta acción es solo para cuentas")
    login = anon_client.post("/api/v1/auth/login", data={"username": "mesa", "password": "clave-de-prueba"})
    assert login.status_code == 200


@pytest.mark.parametrize(
    "method,path",
    [("POST", "/api/v1/clubs"), ("GET", "/api/v1/athletes"), ("GET", "/api/v1/registrations"), ("POST", "/api/v1/matches/1/call")],
)
def test_caso_10_un_token_de_firebase_verificado_no_da_acceso_a_un_endpoint_del_admin_ni_del_equipo(
    anon_client, client, account_headers, method, path
):
    resp = anon_client.request(method, path, headers=account_headers(), json={"name": "Club Intruso"})

    assert (resp.status_code, resp.json()["detail"]) == (403, "No tienes permiso para esta acción")
    assert client.get("/api/v1/clubs").json() == []


def test_caso_10_un_token_de_firebase_invalido_en_un_endpoint_del_admin_es_401(anon_client, account_headers):
    resp = anon_client.get("/api/v1/athletes", headers=account_headers(aud="otro-proyecto"))

    assert (resp.status_code, resp.json()["detail"]) == (401, INVALID)


def test_caso_11_un_token_de_firebase_en_una_lectura_de_token_opcional_se_responde_como_sin_token(
    anon_client, client, account_headers, draft_tournament
):
    url = f"/api/v1/tournaments/{draft_tournament['id']}"
    anonymous = anon_client.get(url)

    with_account = anon_client.get(url, headers=account_headers())

    assert anonymous.status_code == 404
    assert (with_account.status_code, with_account.json()) == (anonymous.status_code, anonymous.json())
    assert anon_client.get("/api/v1/tournaments", headers=account_headers()).json() == []


def test_caso_12_la_cuenta_no_tiene_roles_del_equipo(anon_client, account_headers):
    headers = account_headers()

    assert anon_client.get("/api/v1/auth/me", headers=headers).status_code == 403
    assert anon_client.get("/api/v1/tournaments/1/awards", headers=headers).status_code == 403
    assert anon_client.put("/api/v1/matches/1/inspection", headers=headers, json={}).status_code == 403
    assert anon_client.get(ACCOUNT, headers=headers).status_code == 200


@pytest.fixture()
def three_accounts(anon_client, account_headers):
    for uid, email, name in [("u1", "jose@example.com", "José Pérez"), ("u2", "ana@example.com", None), ("u3", "Luis@Example.com", "Luis")]:
        assert anon_client.get(ACCOUNT, headers=account_headers(uid, email=email, name=name)).status_code == 200


def test_caso_13_el_admin_lista_las_cuentas_por_correo_y_las_busca_sin_mayusculas_ni_tildes(client, three_accounts):
    listed = client.get("/api/v1/accounts").json()

    assert [a["email"] for a in listed] == ["ana@example.com", "jose@example.com", "Luis@Example.com"]
    assert set(listed[0]) == {"id", "email", "name", "is_active"}
    assert [a["email"] for a in client.get("/api/v1/accounts", params={"q": "JOSE"}).json()] == ["jose@example.com"]
    assert [a["email"] for a in client.get("/api/v1/accounts", params={"q": "pérez"}).json()] == ["jose@example.com"]
    assert [a["email"] for a in client.get("/api/v1/accounts", params={"q": "example.com"}).json()] == [
        "ana@example.com", "jose@example.com", "Luis@Example.com",
    ]
    assert client.get("/api/v1/accounts", params={"q": "nadie"}).json() == []


def test_caso_14_el_admin_desactiva_y_reactiva_una_cuenta(anon_client, client, account_headers):
    headers = account_headers()
    account_id = anon_client.get(ACCOUNT, headers=headers).json()["id"]

    off = client.patch(f"/api/v1/accounts/{account_id}", json={"is_active": False})
    assert (off.status_code, off.json()["is_active"]) == (200, False)
    assert anon_client.get(ACCOUNT, headers=headers).status_code == 401
    assert [a["is_active"] for a in client.get("/api/v1/accounts").json()] == [False]
    on = client.patch(f"/api/v1/accounts/{account_id}", json={"is_active": True})
    assert (on.status_code, on.json()["is_active"]) == (200, True)
    assert anon_client.get(ACCOUNT, headers=headers).status_code == 200
    assert client.patch("/api/v1/accounts/999", json={"is_active": False}).status_code == 404


def test_caso_15_ningun_endpoint_publico_devuelve_el_correo_ni_el_nombre_de_una_cuenta(
    anon_client, client, account_headers, club, tournament, category, set_tournament_status
):
    headers = account_headers("uid-1", email="privado@example.com", name="Nombre Privado Cuenta")
    athlete = create_my_athlete(anon_client, headers, club)
    assert anon_client.post(
        f"{ACCOUNT}/registrations", headers=headers, json={"athlete_id": athlete["id"], "category_id": category["id"]}
    ).status_code == 201
    set_tournament_status(client, tournament["id"], "weigh_in")
    public_urls = [
        "/api/v1/clubs", f"/api/v1/clubs/{club['id']}", "/api/v1/tournaments", f"/api/v1/tournaments/{tournament['id']}",
        "/api/v1/categories", f"/api/v1/categories/{category['id']}", f"/api/v1/categories/{category['id']}/registrants",
        f"/api/v1/tournaments/{tournament['id']}/live", f"/api/v1/tournaments/{tournament['id']}/ranking",
        f"/api/v1/tournaments/{tournament['id']}/podiums", f"/api/v1/tournaments/{tournament['id']}/athletes/{athlete['id']}/matches",
    ]

    for url in public_urls:
        resp = anon_client.get(url)
        assert resp.status_code != 500, url
        assert "privado@example.com" not in resp.text and "Nombre Privado Cuenta" not in resp.text, url
