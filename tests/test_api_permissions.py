"""Permisos por rol de cada endpoint: la lista está en `tests/permissions.py`."""

import pytest

from app.auth import create_access_token
from app.main import app
from tests.permissions import ADMIN, INSPECTOR, PERMISSIONS, TEAM_ROLES, WEIGH_IN, can

VIEWERS = ["anonymous", *TEAM_ROLES, ADMIN, "env_admin"]
PATH_IDS = dict.fromkeys(
    ("area_id", "athlete_id", "bracket_id", "category_id", "club_id", "match_id", "registration_id", "tournament_id", "user_id"), 1
)


def all_operations():
    return {(method.upper(), path) for path, operations in app.openapi()["paths"].items() for method in operations}


def test_every_endpoint_has_its_permissions_decided():
    operations = all_operations()

    assert len(operations) > 50, "el inventario no está viendo las rutas de la API"
    assert operations - set(PERMISSIONS) == set(), "endpoint sin decidir qué roles pueden usarlo: sumarlo a PERMISSIONS"
    assert set(PERMISSIONS) - operations == set(), "PERMISSIONS lista un endpoint que ya no existe"


@pytest.fixture()
def tokens(client):
    result = {"anonymous": None, "env_admin": create_access_token("admin")}
    for role in (*TEAM_ROLES, ADMIN):
        resp = client.post(
            "/api/v1/team-users", json={"username": f"user_{role}", "password": "clave-de-prueba", "roles": [role]}
        )
        assert resp.status_code == 201
        result[role] = create_access_token(f"user_{role}", team=True)
    return result


@pytest.mark.parametrize("viewer", VIEWERS)
def test_each_role_can_use_exactly_the_endpoints_the_table_gives_it(viewer, anon_client, tokens):
    headers = {"Authorization": f"Bearer {tokens[viewer]}"} if tokens[viewer] else {}
    roles = None if viewer == "anonymous" else frozenset({ADMIN if viewer == "env_admin" else viewer})
    wrong = []
    for (method, path), permission in sorted(PERMISSIONS.items()):
        status = anon_client.request(method, path.format_map(PATH_IDS), headers=headers).status_code
        if can(roles, permission):
            ok = status not in (401, 403) and status < 500
        else:
            ok = status == (401 if roles is None else 403)
        if not ok:
            wrong.append(f"{method} {path} → {status}")
    assert wrong == [], f"{viewer}: " + "; ".join(wrong)


def test_a_user_with_two_roles_can_do_what_both_can(client, anon_client):
    client.post(
        "/api/v1/team-users", json={"username": "doble", "password": "clave-de-prueba", "roles": [INSPECTOR, WEIGH_IN]}
    )
    headers = {"Authorization": f"Bearer {create_access_token('doble', team=True)}"}

    assert anon_client.put("/api/v1/matches/1/inspection", headers=headers, json={}).status_code == 404
    assert anon_client.get("/api/v1/registrations", headers=headers).status_code == 200
    assert anon_client.post("/api/v1/matches/1/call", headers=headers).status_code == 403
