"""Tabla «Cuentas con Firebase» de la 0.13.0 (docs/BACKLOG.md). El número de cada caso es la fila de la tabla."""

import time

import jwt

from app.services.firebase_auth import SigningKeysUnavailable, get_signing_key
from app.main import app
from app.auth import create_access_token
from app.services import accounts
from tests.account_scene import ACCOUNT, create_my_athlete
from tests.firebase_double import FirebaseDouble

INVALID = "Token inválido"
ACCOUNTS_ONLY = "Esta acción es solo para cuentas"
NO_PERMISSION = "No tienes permiso para esta acción"


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_casos_1_2_11_12_el_primer_login_crea_la_cuenta_el_mismo_uid_la_actualiza_y_no_tiene_roles_del_equipo(
    anon_client, client, account_headers, draft_tournament
):
    first = anon_client.get(ACCOUNT, headers=account_headers("uid-1", email="ana@example.com", name="Ana"))
    assert first.status_code == 200
    assert first.json() == {"id": first.json()["id"], "email": "ana@example.com", "name": "Ana", "is_active": True}

    second = anon_client.get(ACCOUNT, headers=account_headers("uid-1", email="ana.nueva@example.com", name="Ana María"))
    assert second.json() == {**first.json(), "email": "ana.nueva@example.com", "name": "Ana María"}
    assert anon_client.get(f"{ACCOUNT}/athletes", headers=account_headers("uid-1")).status_code == 200
    assert len(client.get("/api/v1/accounts").json()) == 1

    # Caso 12: la cuenta no tiene roles del equipo.
    headers = account_headers("uid-1")
    assert anon_client.get("/api/v1/auth/me", headers=headers).status_code == 403
    assert anon_client.get("/api/v1/tournaments/1/awards", headers=headers).status_code == 403
    assert anon_client.put("/api/v1/matches/1/inspection", headers=headers, json={}).status_code == 403

    # Caso 11: en una lectura de token opcional se responde como sin token.
    url = f"/api/v1/tournaments/{draft_tournament['id']}"
    anonymous, with_account = anon_client.get(url), anon_client.get(url, headers=headers)
    assert anonymous.status_code == 404
    assert (with_account.status_code, with_account.json()) == (anonymous.status_code, anonymous.json())
    assert anon_client.get("/api/v1/tournaments", headers=headers).json() == []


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


def test_casos_4_a_10_un_token_que_no_corresponde_no_entra_ni_crea_nada(anon_client, client, firebase, account_headers, monkeypatch):
    """Cada fila es (qué se prueba, método, ruta, headers, (código, detail) esperados). Junta los desvíos antes de fallar."""
    now = int(time.time())
    good_claims = {
        "iss": f"https://securetoken.google.com/{firebase.project_id}", "aud": firebase.project_id, "sub": "uid-1",
        "iat": now, "exp": now + 3600, "auth_time": now, "email": "ana@example.com", "email_verified": True,
    }
    bad_claims = [  # caso 5: un claim malo o ausente
        {"aud": "otro-proyecto"}, {"iss": "https://securetoken.google.com/otro-proyecto"}, {"sub": ""},
        {"iat": now + 3600}, {"auth_time": now + 3600},
        {"exp": None}, {"iat": None}, {"aud": None}, {"iss": None}, {"sub": None}, {"auth_time": None},
    ]
    someone_elses_key = FirebaseDouble(project_id=firebase.project_id, kid=firebase.kid).id_token()
    rows = [
        ("caso 4: vencido", "GET", ACCOUNT, account_headers(exp=now - 3600, iat=now - 7200), (401, "El token venció; inicia sesión de nuevo")),
        *[(f"caso 5: {claims}", "GET", ACCOUNT, bearer(firebase.id_token(**claims)), (401, INVALID)) for claims in bad_claims],
        ("caso 5: firma de una clave que no es de Google", "GET", ACCOUNT, bearer(someone_elses_key), (401, INVALID)),
        # La lista de algoritmos es fija (`RS256`): ni un `HS256` firmado con un secreto ni uno `none` pasan.
        ("caso 5: HS256", "GET", ACCOUNT, bearer(jwt.encode(good_claims, "clave-cualquiera-de-32-bytes-o-mas-0123", algorithm="HS256", headers={"kid": firebase.kid})), (401, INVALID)),
        ("caso 5: none", "GET", ACCOUNT, bearer(jwt.encode(good_claims, None, algorithm="none", headers={"kid": firebase.kid})), (401, INVALID)),
        ("caso 5b: kid que Google no publica", "GET", ACCOUNT, account_headers(kid="clave-inventada"), (401, INVALID)),
        ("caso 7: correo sin verificar", "GET", ACCOUNT, account_headers(email_verified=False), (403, "Verifica tu correo para continuar")),
        ("caso 7: sin correo", "GET", ACCOUNT, account_headers(email=None), (403, "Verifica tu correo para continuar")),
        ("caso 9: token del admin", "GET", ACCOUNT, bearer(create_access_token("admin")), (403, ACCOUNTS_ONLY)),
        ("caso 9: token del equipo", "GET", ACCOUNT, bearer(create_access_token("mesa", team=True)), (403, ACCOUNTS_ONLY)),
        # Caso 10: un token de Firebase verificado no abre un endpoint del admin ni del equipo; uno inválido es 401.
        *[
            (f"caso 10: {method} {path}", method, path, account_headers(), (403, NO_PERMISSION))
            for method, path in [("POST", "/api/v1/clubs"), ("GET", "/api/v1/athletes"), ("GET", "/api/v1/registrations"), ("POST", "/api/v1/matches/1/call")]
        ],
        ("caso 10: inválido en un endpoint del admin", "GET", "/api/v1/athletes", account_headers(aud="otro-proyecto"), (401, INVALID)),
    ]
    assert client.post("/api/v1/team-users", json={"username": "mesa", "password": "clave-de-prueba", "roles": ["control_table"]}).status_code == 201

    wrong = []
    for label, method, path, headers, expected in rows:
        resp = anon_client.request(method, path, headers=headers, json={"name": "Club Intruso"})
        if (resp.status_code, resp.json()["detail"]) != expected:
            wrong.append(f"{label} → {resp.status_code} {resp.json()['detail']}")
    assert wrong == []
    assert client.get("/api/v1/accounts").json() == [] and client.get("/api/v1/clubs").json() == []
    assert anon_client.post("/api/v1/auth/login", data={"username": "mesa", "password": "clave-de-prueba"}).status_code == 200

    # Caso 6: sin FIREBASE_PROJECT_ID un token de Firebase es inválido y el login sigue.
    headers = account_headers()
    monkeypatch.delenv("FIREBASE_PROJECT_ID")
    resp = anon_client.get(ACCOUNT, headers=headers)
    assert (resp.status_code, resp.json()["detail"]) == (401, INVALID)
    assert anon_client.post("/api/v1/auth/login", data={"username": "admin", "password": "admin"}).status_code == 200
    monkeypatch.setenv("FIREBASE_PROJECT_ID", firebase.project_id)

    # Caso 5c: sin poder bajar las claves de Google es 503.
    def unreachable(kid):
        raise SigningKeysUnavailable("sin red")

    app.dependency_overrides[get_signing_key] = lambda: unreachable
    resp = anon_client.get(ACCOUNT, headers=headers)
    assert (resp.status_code, resp.json()["detail"]) == (503, "No se pudo verificar la sesión; intenta de nuevo")


def test_casos_8_13_14_el_admin_lista_busca_desactiva_y_reactiva_cuentas(anon_client, client, account_headers):
    for uid, email, name in [("u1", "jose@example.com", "José Pérez"), ("u2", "ana@example.com", None), ("u3", "Luis@Example.com", "Luis")]:
        assert anon_client.get(ACCOUNT, headers=account_headers(uid, email=email, name=name)).status_code == 200
    emails = lambda **params: [a["email"] for a in client.get("/api/v1/accounts", params=params).json()]

    # Caso 13: por correo, y la búsqueda no distingue mayúsculas ni tildes.
    listed = client.get("/api/v1/accounts").json()
    assert [a["email"] for a in listed] == ["ana@example.com", "jose@example.com", "Luis@Example.com"]
    assert set(listed[0]) == {"id", "email", "name", "is_active"}
    assert emails(q="JOSE") == emails(q="pérez") == ["jose@example.com"]
    assert emails(q="example.com") == ["ana@example.com", "jose@example.com", "Luis@Example.com"]
    assert emails(q="nadie") == []

    # Casos 8 y 14: desactivada, su próximo request es 401; reactivada, vuelve a entrar.
    headers = account_headers("u2")
    account_id = listed[0]["id"]
    off = client.patch(f"/api/v1/accounts/{account_id}", json={"is_active": False})
    assert (off.status_code, off.json()["is_active"]) == (200, False)
    resp = anon_client.get(f"{ACCOUNT}/athletes", headers=headers)
    assert (resp.status_code, resp.json()["detail"]) == (401, INVALID)
    assert [a["is_active"] for a in client.get("/api/v1/accounts").json()] == [False, True, True]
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
