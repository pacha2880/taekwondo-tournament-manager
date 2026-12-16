"""Valores que no caben en la columna de Postgres: SQLite los guarda igual, así que sin estos límites la suite pasaba
y en producción la API respondía 500 en vez de 422.

Las listas de casos se recorren en un solo test que junta todo lo que no dio 422: el `assert` muestra cada caso roto."""

import re

import pytest
from pydantic import ValidationError

from app.main import app
from app.schemas import INT4_MAX, RoundScoreCreate

TOO_BIG = INT4_MAX + 1

ATHLETE = {"name": "Ana Rojas", "birth_date": "2011-02-03", "gender": "female", "grade": "kup_4", "weight_kg": 36}
TOURNAMENT = {"name": "Copa", "date": "2026-11-15", "location": "Cochabamba"}
DO_NOT_FIT = [
    ("post", "/api/v1/clubs", lambda ids: {"name": "x" * 121}),
    ("patch", "/api/v1/clubs/{club}", lambda ids: {"name": "x" * 121}),
    ("post", "/api/v1/athletes", lambda ids: {**ATHLETE, "club_id": ids["club"], "name": "x" * 121}),
    ("patch", "/api/v1/athletes/{athlete}", lambda ids: {"name": "x" * 121}),
    ("post", "/api/v1/tournaments", lambda ids: {**TOURNAMENT, "name": "x" * 151}),
    ("post", "/api/v1/tournaments", lambda ids: {**TOURNAMENT, "location": "x" * 151}),
    ("patch", "/api/v1/tournaments/{tournament}", lambda ids: {"name": "x" * 151}),
    ("patch", "/api/v1/tournaments/{tournament}", lambda ids: {"location": "x" * 151}),
    ("post", "/api/v1/athletes", lambda ids: {**ATHLETE, "club_id": TOO_BIG}),
    ("patch", "/api/v1/athletes/{athlete}", lambda ids: {"club_id": TOO_BIG}),
    ("post", "/api/v1/registrations", lambda ids: {"athlete_id": TOO_BIG, "category_id": ids["category"]}),
    ("post", "/api/v1/registrations", lambda ids: {"athlete_id": ids["athlete"], "category_id": TOO_BIG}),
]


def test_values_that_do_not_fit_the_column_are_rejected(client, club, athlete, tournament, category):
    ids = {"club": club["id"], "athlete": athlete["id"], "tournament": tournament["id"], "category": category["id"]}

    not_rejected = [
        (method, path, body(ids), resp.status_code)
        for method, path, body in DO_NOT_FIT
        if (resp := getattr(client, method)(path.format(**ids), json=body(ids))).status_code != 422
    ]

    assert not_rejected == []
    assert client.post("/api/v1/clubs", json={"name": "x" * 120}).status_code == 201  # justo el largo de la columna


def test_round_points_must_fit_the_column():
    for points in [{"red_points": TOO_BIG}, {"blue_points": TOO_BIG}, {"round_number": TOO_BIG}, {"round_number": 0}]:
        with pytest.raises(ValidationError):
            RoundScoreCreate(**{"round_number": 1, "red_points": 0, "blue_points": 0, **points})


def _id_inputs():
    """Cada parámetro de ruta o de query que termina en _id, sacado del openapi: una ruta nueva queda cubierta sola."""
    for path, operations in app.openapi()["paths"].items():
        for method, operation in operations.items():
            for param in operation.get("parameters", []):
                if param["name"].endswith("_id"):
                    yield method, path, param["name"], param["in"]


def _call_with_id(client, method, path, name, where, value, headers=None):
    path_values = {n: 1 for n in re.findall(r"{(\w+)}", path)}
    query = {"tournament_id": 1}  # obligatorio en eligible-categories; en el resto es un filtro más
    if where == "path":
        path_values[name] = value
    else:
        query[name] = value
    return client.request(method, path.format(**path_values), params=query, headers=headers)


def test_ids_outside_int4_are_rejected(client, account_headers):
    inputs = list(_id_inputs())
    not_rejected = []
    for method, path, name, where in inputs:
        headers = account_headers() if path.startswith("/api/v1/account/") else None  # el token del admin da 403 ahí, antes del 422
        for value in [INT4_MAX + 1, -INT4_MAX - 2]:
            status = _call_with_id(client, method, path, name, where, value, headers).status_code
            if status != 422:
                not_rejected.append((method, path, name, value, status))

    assert len(inputs) >= 15, "el inventario no está viendo los parámetros _id"
    assert not_rejected == []


def test_ids_inside_int4_that_do_not_exist_are_404(client):
    for value in [INT4_MAX, 0, -1]:
        assert client.get(f"/api/v1/clubs/{value}").status_code == 404
        assert client.get(f"/api/v1/athletes/{value}/eligible-categories", params={"tournament_id": value}).status_code == 404
