"""Usuarios del equipo y roles (0.12.0, tabla «Usuarios y roles» de docs/BACKLOG.md): un test por fila."""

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


def test_caso_1_admin_login_from_env_adds_admin_role(anon_client):
    resp = login(anon_client, "admin", "admin")

    assert resp.status_code == 200
    assert resp.json()["roles"] == ["admin"]
    assert resp.json()["token_type"] == "bearer"


def test_caso_2_create_user_never_returns_password_or_hash(client, db_session):
    resp = create_user(client, roles=["control_table"])

    assert resp.status_code == 201
    body = resp.json()
    assert set(body) == {"id", "username", "roles", "is_active"}
    assert (body["username"], body["roles"], body["is_active"]) == ("mesa1", ["control_table"], True)
    assert PASSWORD not in resp.text and "argon2" not in resp.text
    stored = db_session.get(TeamUser, body["id"]).password_hash
    assert stored.startswith("$argon2") and PASSWORD not in stored
    assert PASSWORD not in client.get("/api/v1/team-users").text


@pytest.mark.parametrize("username", ["mesa1", "admin"])
def test_caso_3_duplicate_or_env_admin_username_is_409(client, username):
    create_user(client)

    resp = create_user(client, username=username)

    assert resp.status_code == 409


@pytest.mark.parametrize(
    "payload",
    [
        {"username": "x", "password": PASSWORD, "roles": []},
        {"username": "x", "password": PASSWORD, "roles": ["capitan"]},
        {"username": "x", "password": PASSWORD, "roles": ["inspector", "inspector"]},
        {"username": "x", "password": "corta", "roles": ["inspector"]},
        {"username": "", "password": PASSWORD, "roles": ["inspector"]},
        {"username": "x" * 61, "password": PASSWORD, "roles": ["inspector"]},
    ],
)
def test_caso_4_invalid_user_is_422(client, payload):
    assert client.post("/api/v1/team-users", json=payload).status_code == 422


def test_caso_5_team_user_logs_in_with_roles(client, anon_client):
    create_user(client)

    resp = login(anon_client)

    assert resp.status_code == 200
    body = resp.json()
    assert body["roles"] == ["control_table"]
    assert body["expires_in"] == int(TOKEN_TTL.total_seconds())
    claims = jwt.decode(body["access_token"], secret_key(), algorithms=["HS256"])
    assert claims["sub"] == "mesa1" and claims["exp"] - claims["iat"] == body["expires_in"]


def test_caso_6_wrong_login_is_the_same_401_in_every_case(client, anon_client):
    create_user(client)
    create_user(client, username="inactivo")
    client.patch("/api/v1/team-users/2", json={"is_active": False})

    attempts = [("mesa1", "otra-contraseña"), ("nadie", PASSWORD), ("inactivo", PASSWORD)]

    for username, password in attempts:
        resp = login(anon_client, username, password)
        assert resp.status_code == 401
        assert resp.json()["detail"] == WRONG_LOGIN
        assert resp.headers["www-authenticate"] == "Bearer"


def test_caso_7_patch_changes_only_what_is_sent(client, anon_client):
    user = create_user(client, roles=["control_table"]).json()
    url = f"/api/v1/team-users/{user['id']}"

    only_roles = client.patch(url, json={"roles": ["inspector", "weigh_in"]})
    assert only_roles.status_code == 200
    assert sorted(only_roles.json()["roles"]) == ["inspector", "weigh_in"]
    assert login(anon_client).status_code == 200  # la contraseña no cambió

    client.patch(url, json={"password": "contraseña-nueva"})
    assert login(anon_client).status_code == 401
    assert login(anon_client, password="contraseña-nueva").status_code == 200

    deactivated = client.patch(url, json={"is_active": False}).json()
    assert deactivated["is_active"] is False and sorted(deactivated["roles"]) == ["inspector", "weigh_in"]

    assert client.patch("/api/v1/team-users/999", json={"is_active": True}).status_code == 404


def test_caso_7_roles_replace_the_whole_list_even_with_a_kept_role(client):
    user = create_user(client, roles=["inspector", "weigh_in"]).json()

    resp = client.patch(f"/api/v1/team-users/{user['id']}", json={"roles": ["weigh_in", "awards"]})

    assert resp.status_code == 200
    assert sorted(resp.json()["roles"]) == ["awards", "weigh_in"]


def test_caso_8_deactivated_user_with_a_live_token_gets_401(client, anon_client):
    user = create_user(client).json()
    headers = bearer(anon_client)
    assert anon_client.get("/api/v1/auth/me", headers=headers).status_code == 200

    client.patch(f"/api/v1/team-users/{user['id']}", json={"is_active": False})

    assert anon_client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_caso_9_changed_roles_apply_to_a_live_token(client, anon_client):
    user = create_user(client, roles=["control_table"]).json()
    headers = bearer(anon_client)

    client.patch(f"/api/v1/team-users/{user['id']}", json={"roles": ["awards"]})

    assert anon_client.get("/api/v1/auth/me", headers=headers).json()["roles"] == ["awards"]


def test_caso_10_user_with_two_roles_has_both(client, anon_client):
    create_user(client, roles=["inspector", "weigh_in"])

    assert sorted(login(anon_client).json()["roles"]) == ["inspector", "weigh_in"]
    me = anon_client.get("/api/v1/auth/me", headers=bearer(anon_client)).json()
    assert sorted(me["roles"]) == ["inspector", "weigh_in"]


def test_caso_11_team_admin_can_do_everything_including_creating_users(client, anon_client):
    create_user(client, username="jefe", roles=["admin"])
    headers = bearer(anon_client, "jefe")

    created = anon_client.post(
        "/api/v1/team-users", json={"username": "otro", "password": PASSWORD, "roles": ["awards"]}, headers=headers
    )
    club = anon_client.post("/api/v1/clubs", json={"name": "Dojang Jefe"}, headers=headers)

    assert created.status_code == 201 and club.status_code == 201


def test_caso_12_token_without_the_role_is_403_and_no_token_is_401(client, anon_client):
    create_user(client)
    headers = bearer(anon_client)
    payload = {"username": "x", "password": PASSWORD, "roles": ["awards"]}

    forbidden = anon_client.post("/api/v1/team-users", json=payload, headers=headers)
    assert forbidden.status_code == 403
    assert forbidden.json()["detail"] == "No tienes permiso para esta acción"
    assert anon_client.get("/api/v1/team-users", headers=headers).status_code == 403
    assert anon_client.post("/api/v1/team-users", json=payload).status_code == 401
    assert anon_client.post("/api/v1/team-users", json=payload, headers={"Authorization": "Bearer basura"}).status_code == 401


def test_caso_13_me_returns_username_and_roles(client, anon_client):
    create_user(client, roles=["inspector"])

    assert client.get("/api/v1/auth/me").json() == {"username": "admin", "roles": ["admin"]}
    assert anon_client.get("/api/v1/auth/me", headers=bearer(anon_client)).json() == {
        "username": "mesa1",
        "roles": ["inspector"],
    }
    assert anon_client.get("/api/v1/auth/me").status_code == 401


def test_caso_14_users_are_never_deleted(client):
    user = create_user(client).json()

    assert client.delete(f"/api/v1/team-users/{user['id']}").status_code == 405


def test_caso_15_the_same_user_serves_in_every_tournament(client, anon_client):
    create_user(client)
    for name in ("Copa Uno", "Copa Dos"):
        client.post("/api/v1/tournaments", json={"name": name, "date": "2026-11-15", "location": "San Salvador"})
    headers = bearer(anon_client)

    assert anon_client.get("/api/v1/auth/me", headers=headers).status_code == 200
    assert "tournament" not in create_user(client, username="mesa2").json()


def test_caso_16_optional_token_of_a_non_admin_role_answers_as_anonymous(client, anon_client):
    client.post("/api/v1/tournaments", json={"name": "En borrador", "date": "2026-11-15", "location": "San Salvador"})
    create_user(client)
    create_user(client, username="jefe", roles=["admin"])

    as_admin = client.get("/api/v1/tournaments").json()
    as_anonymous = anon_client.get("/api/v1/tournaments").json()
    as_mesa = anon_client.get("/api/v1/tournaments", headers=bearer(anon_client)).json()
    as_team_admin = anon_client.get("/api/v1/tournaments", headers=bearer(anon_client, "jefe")).json()

    assert len(as_admin) == 1 and as_anonymous == [] and as_mesa == []
    assert as_team_admin == as_admin


def test_username_conflict_ignores_case(client):
    create_user(client, username="Mesa1")

    assert create_user(client, username="mesa1").status_code == 409
    assert create_user(client, username="ADMIN").status_code == 409


def test_roles_are_returned_sorted(client):
    created = create_user(client, roles=["weigh_in", "admin", "inspector"]).json()

    assert created["roles"] == ["admin", "inspector", "weigh_in"]
    assert client.get("/api/v1/team-users").json()[0]["roles"] == created["roles"]


def test_a_team_user_named_like_the_env_admin_never_becomes_admin(client, anon_client, db_session, monkeypatch):
    create_user(client, username="jefe", roles=["awards"])
    headers = bearer(anon_client, "jefe")
    monkeypatch.setenv("ADMIN_USERNAME", "jefe")  # error de configuración: el nombre coincide con un usuario del equipo

    assert login(anon_client, "jefe").status_code == 401  # su contraseña ya no sirve: «jefe» es el admin del .env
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

    with pytest.raises(Exception):  # sub desconocido: 401, pero la sesión se cerró igual
        is_admin_request(create_token("nadie"), Session)
    assert closed == [True]
