import jwt
import pytest

from app.auth import TOKEN_TTL, create_access_token as create_token
from app.config import secret_key
from app.models import TeamUser

PASSWORD = "contraseña-segura"
WRONG_LOGIN = "Usuario o contraseña incorrectos"


def create_user(client, username="mesa1", roles=("control_table",), password=PASSWORD):
    return client.post("/api/v1/team-users", json={"username": username, "password": password, "roles": list(roles)})


def login(anon_client, username="mesa1", password=PASSWORD):
    return anon_client.post("/api/v1/auth/login", data={"username": username, "password": password})


def bearer(anon_client, username="mesa1", password=PASSWORD):
    return {"Authorization": f"Bearer {login(anon_client, username, password).json()['access_token']}"}


def test_usuarios_casos_1_5_10_13_el_login_y_me_dan_el_usuario_y_sus_roles_ordenados(client, anon_client):
    env_admin = login(anon_client, "admin", "admin")
    assert env_admin.status_code == 200
    assert (env_admin.json()["roles"], env_admin.json()["token_type"]) == (["admin"], "bearer")
    create_user(client, roles=["control_table"])
    create_user(client, username="doble", roles=["weigh_in", "inspector"])
    created = create_user(client, username="jefe", roles=["weigh_in", "admin", "inspector"]).json()

    resp = login(anon_client)
    assert resp.status_code == 200
    body = resp.json()
    assert body["roles"] == ["control_table"]
    assert body["expires_in"] == int(TOKEN_TTL.total_seconds())
    claims = jwt.decode(body["access_token"], secret_key(), algorithms=["HS256"])
    assert claims["sub"] == "mesa1" and claims["exp"] - claims["iat"] == body["expires_in"]

    assert created["roles"] == ["admin", "inspector", "weigh_in"]
    assert [u["roles"] for u in client.get("/api/v1/team-users").json() if u["username"] == "jefe"] == [created["roles"]]
    assert login(anon_client, "doble").json()["roles"] == ["inspector", "weigh_in"]
    assert client.get("/api/v1/auth/me").json() == {"username": "admin", "roles": ["admin"]}
    assert anon_client.get("/api/v1/auth/me", headers=bearer(anon_client)).json() == {"username": "mesa1", "roles": ["control_table"]}
    assert anon_client.get("/api/v1/auth/me", headers=bearer(anon_client, "doble")).json() == {"username": "doble", "roles": ["inspector", "weigh_in"]}
    assert anon_client.get("/api/v1/auth/me").status_code == 401


def test_usuarios_casos_2_14_15_crear_nunca_devuelve_la_contrasena_y_el_usuario_no_se_borra_ni_es_de_un_torneo(
    client, anon_client, db_session
):
    client.post("/api/v1/tournaments", json={"name": "Copa Uno", "date": "2026-11-15", "location": "San Salvador"})

    resp = create_user(client, roles=["control_table"])

    assert resp.status_code == 201
    body = resp.json()
    assert set(body) == {"id", "username", "roles", "is_active"}
    assert (body["username"], body["roles"], body["is_active"]) == ("mesa1", ["control_table"], True)
    assert PASSWORD not in resp.text and "argon2" not in resp.text
    stored = db_session.get(TeamUser, body["id"]).password_hash
    assert stored.startswith("$argon2") and PASSWORD not in stored
    assert PASSWORD not in client.get("/api/v1/team-users").text
    assert anon_client.get("/api/v1/auth/me", headers=bearer(anon_client)).status_code == 200
    assert client.delete(f"/api/v1/team-users/{body['id']}").status_code == 405


def test_usuarios_casos_3_4_un_nombre_repetido_sin_importar_mayusculas_es_409_y_un_usuario_invalido_422(client):
    assert create_user(client, username="Mesa1").status_code == 201

    repeated_or_env_admin = ("Mesa1", "mesa1", "admin", "ADMIN")
    for username in repeated_or_env_admin:
        assert create_user(client, username=username).status_code == 409, username
    invalid = [
        {"username": "x", "password": PASSWORD, "roles": []},
        {"username": "x", "password": PASSWORD, "roles": ["capitan"]},
        {"username": "x", "password": PASSWORD, "roles": ["inspector", "inspector"]},
        {"username": "x", "password": "corta", "roles": ["inspector"]},
        {"username": "", "password": PASSWORD, "roles": ["inspector"]},
        {"username": "x" * 61, "password": PASSWORD, "roles": ["inspector"]},
    ]
    for payload in invalid:
        assert client.post("/api/v1/team-users", json=payload).status_code == 422, payload


def test_usuarios_casos_6_a_9_el_patch_cambia_solo_lo_enviado_y_vale_para_un_token_vivo(client, anon_client):
    user = create_user(client, roles=["control_table"]).json()
    url = f"/api/v1/team-users/{user['id']}"
    headers = bearer(anon_client)

    only_roles = client.patch(url, json={"roles": ["inspector", "weigh_in"]})
    assert (only_roles.status_code, only_roles.json()["roles"]) == (200, ["inspector", "weigh_in"])
    password_unchanged = login(anon_client)
    assert password_unchanged.status_code == 200
    assert anon_client.get("/api/v1/auth/me", headers=headers).json()["roles"] == ["inspector", "weigh_in"]
    whole_list_replaced_keeping_one = client.patch(url, json={"roles": ["weigh_in", "awards"]})
    assert (whole_list_replaced_keeping_one.status_code, whole_list_replaced_keeping_one.json()["roles"]) == (
        200, ["awards", "weigh_in"]
    )

    client.patch(url, json={"password": "contraseña-nueva"})
    assert login(anon_client, password="contraseña-nueva").status_code == 200
    wrong_password = login(anon_client)

    deactivated = client.patch(url, json={"is_active": False}).json()
    assert deactivated["is_active"] is False and deactivated["roles"] == ["awards", "weigh_in"]
    assert anon_client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert client.patch("/api/v1/team-users/999", json={"is_active": True}).status_code == 404

    unknown_user, deactivated_user = login(anon_client, "nadie"), login(anon_client, password="contraseña-nueva")
    for resp in (wrong_password, unknown_user, deactivated_user):
        assert (resp.status_code, resp.json()["detail"], resp.headers["www-authenticate"]) == (401, WRONG_LOGIN, "Bearer")


def test_usuarios_casos_11_12_16_cada_token_puede_lo_de_su_rol(client, anon_client):
    client.post("/api/v1/tournaments", json={"name": "En borrador", "date": "2026-11-15", "location": "San Salvador"})
    create_user(client)
    create_user(client, username="jefe", roles=["admin"])
    control_table, team_admin = bearer(anon_client), bearer(anon_client, "jefe")
    payload = {"username": "x", "password": PASSWORD, "roles": ["awards"]}

    assert anon_client.post("/api/v1/team-users", json=payload, headers=team_admin).status_code == 201
    assert anon_client.post("/api/v1/clubs", json={"name": "Dojang Jefe"}, headers=team_admin).status_code == 201
    forbidden = anon_client.post("/api/v1/team-users", json=payload, headers=control_table)
    assert (forbidden.status_code, forbidden.json()["detail"]) == (403, "No tienes permiso para esta acción")
    assert anon_client.get("/api/v1/team-users", headers=control_table).status_code == 403
    assert anon_client.post("/api/v1/team-users", json=payload).status_code == 401
    assert anon_client.post("/api/v1/team-users", json=payload, headers={"Authorization": "Bearer basura"}).status_code == 401
    as_admin = client.get("/api/v1/tournaments").json()
    assert len(as_admin) == 1
    assert anon_client.get("/api/v1/tournaments").json() == anon_client.get("/api/v1/tournaments", headers=control_table).json() == []
    assert anon_client.get("/api/v1/tournaments", headers=team_admin).json() == as_admin


def test_a_team_user_named_like_the_env_admin_never_becomes_admin(client, anon_client, db_session, monkeypatch):
    create_user(client, username="jefe", roles=["awards"])
    headers = bearer(anon_client, "jefe")
    monkeypatch.setenv("ADMIN_USERNAME", "jefe")

    own_password_no_longer_works = login(anon_client, "jefe")
    assert own_password_no_longer_works.status_code == 401
    assert login(anon_client, "jefe", "admin").json()["roles"] == ["admin"]
    me = anon_client.get("/api/v1/auth/me", headers=headers).json()
    assert me == {"username": "jefe", "roles": ["awards"]}
    assert anon_client.post("/api/v1/clubs", json={"name": "X"}, headers=headers).status_code == 403


def test_token_checks_close_their_database_session():
    from app.auth import is_admin_request

    closed = []

    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            closed.append(True)

        def scalars(self, *args):
            class Empty:
                def first(self):
                    return None

            return Empty()

    unknown_subject = create_token("nadie")
    with pytest.raises(Exception):
        is_admin_request(unknown_subject, Session)
    assert closed == [True]
