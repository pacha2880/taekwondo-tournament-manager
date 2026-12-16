"""Permisos por rol de cada endpoint: la lista está en `tests/permissions.py`."""

from app.auth import create_access_token
from app.main import app
from tests.permissions import ADMIN, INSPECTOR, PERMISSIONS, TEAM_ROLES, WEIGH_IN, can

PATH_IDS = dict.fromkeys(
    ("account_id", "area_id", "athlete_id", "bracket_id", "category_id", "club_id", "match_id", "registration_id", "tournament_id", "user_id"), 1
)


def all_operations():
    return {(method.upper(), path) for path, operations in app.openapi()["paths"].items() for method in operations}


def team_headers(client, username, roles):
    resp = client.post("/api/v1/team-users", json={"username": username, "password": "clave-de-prueba", "roles": list(roles)})
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {create_access_token(username, team=True)}"}


def test_every_endpoint_has_its_permissions_decided():
    operations = all_operations()

    assert len(operations) > 50, "el inventario no está viendo las rutas de la API"
    assert operations - set(PERMISSIONS) == set(), "endpoint sin decidir qué roles pueden usarlo: sumarlo a PERMISSIONS"
    assert set(PERMISSIONS) - operations == set(), "PERMISSIONS lista un endpoint que ya no existe"


def test_each_role_can_use_exactly_the_endpoints_the_table_gives_it(client, anon_client):
    """Cada rol del equipo, el rol `admin` de un usuario, el admin del .env, sin token y un usuario con dos roles (puede lo
    que puede cada uno). Junta todos los desvíos antes de fallar, para ver la matriz entera."""
    viewers = {  # nombre → (roles del que llama, headers)
        "anonymous": (None, {}),
        "env_admin": (frozenset({ADMIN}), {"Authorization": f"Bearer {create_access_token('admin')}"}),
        **{role: (frozenset({role}), team_headers(client, f"user_{role}", [role])) for role in (*TEAM_ROLES, ADMIN)},
        "inspector+weigh_in": (frozenset({INSPECTOR, WEIGH_IN}), team_headers(client, "doble", [INSPECTOR, WEIGH_IN])),
    }
    wrong = []
    for viewer, (roles, headers) in viewers.items():
        for (method, path), permission in sorted(PERMISSIONS.items()):
            status = anon_client.request(method, path.format_map(PATH_IDS), headers=headers).status_code
            if can(roles, permission):
                ok = status not in (401, 403) and status < 500
            else:
                ok = status == (401 if roles is None else 403)
            if not ok:
                wrong.append(f"{viewer}: {method} {path} → {status}")
    assert wrong == [], "; ".join(wrong)


def test_optional_token_reads_answer_a_non_admin_role_exactly_like_an_anonymous_request(
    client, anon_client, club, find_category, register_n_athletes, set_tournament_status
):
    """Fila 16: mismo código y mismo cuerpo que sin token, con un torneo en draft y con inscripciones sin pesar."""
    from tests.test_api_auth import OPTIONAL_TOKEN_ENDPOINTS

    tournament = client.post(
        "/api/v1/tournaments", json={"name": "Copa Fila 16", "date": "2026-11-15", "location": "San Salvador"}
    ).json()
    category = find_category(tournament["id"], "male", "Cadete", "37.1–41 kg")
    athlete_id = client.post(
        "/api/v1/athletes",
        json={"name": "Ana", "ci": "9999999", "birth_date": "2012-01-01", "gender": "male", "grade": "kup_6", "weight_kg": 40, "club_id": club["id"]},
    ).json()["id"]
    role_headers = {role: team_headers(client, f"lector_{role}", [role]) for role in TEAM_ROLES}
    area_id = client.get(f"/api/v1/tournaments/{tournament['id']}/areas").json()[0]["id"]
    values = dict(tournament_id=tournament["id"], category_id=category["id"], club_id=club["id"], athlete_id=athlete_id, area_id=area_id, bracket_id=1)
    urls = [path.format(**values) for _, path in sorted(OPTIONAL_TOKEN_ENDPOINTS) if not path.endswith("/live/stream")]  # no termina: lo cubre el simulador
    assert len(urls) >= 14

    for stage in ("draft", "registration_open"):
        if stage == "registration_open":
            set_tournament_status(client, tournament["id"], "registration_open")
            register_n_athletes(client, club, category, 2)
        for url in urls:
            anonymous = anon_client.get(url)
            for role, headers in role_headers.items():
                as_role = anon_client.get(url, headers=headers)
                assert (as_role.status_code, as_role.json()) == (anonymous.status_code, anonymous.json()), f"{role} en {stage}: {url}"
