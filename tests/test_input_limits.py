import re

import pytest
from pydantic import ValidationError

from app.errors import spanish_message
from app.main import app
from app.schemas.base import INT4_MAX
from app.schemas.matches import RoundScoreCreate

TOO_BIG = INT4_MAX + 1

ATHLETE = {"name": "Ana Rojas", "has_no_ci": True, "birth_date": "2011-02-03", "gender": "female", "grade": "kup_4", "weight_kg": 36}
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


def test_values_that_do_not_fit_the_postgres_column_are_422_and_not_500(client, club, athlete, tournament, category):
    ids = {"club": club["id"], "athlete": athlete["id"], "tournament": tournament["id"], "category": category["id"]}

    not_rejected = [
        (method, path, body(ids), resp.status_code)
        for method, path, body in DO_NOT_FIT
        if (resp := getattr(client, method)(path.format(**ids), json=body(ids))).status_code != 422
    ]

    assert not_rejected == []
    exactly_the_column_length = "x" * 120
    assert client.post("/api/v1/clubs", json={"name": exactly_the_column_length}).status_code == 201


def test_round_points_must_fit_the_column():
    for points in [{"red_points": TOO_BIG}, {"blue_points": TOO_BIG}, {"round_number": TOO_BIG}, {"round_number": 0}]:
        with pytest.raises(ValidationError):
            RoundScoreCreate(**{"round_number": 1, "red_points": 0, "blue_points": 0, **points})


def _id_inputs_from_openapi_so_new_routes_are_covered():
    for path, operations in app.openapi()["paths"].items():
        for method, operation in operations.items():
            for param in operation.get("parameters", []):
                if param["name"].endswith("_id"):
                    yield method, path, param["name"], param["in"]


TOURNAMENT_ID_REQUIRED_BY_ELIGIBLE_CATEGORIES_AND_A_FILTER_ELSEWHERE = {"tournament_id": 1}


def _call_with_id(client, method, path, name, where, value, headers=None):
    path_values = {n: 1 for n in re.findall(r"{(\w+)}", path)}
    query = dict(TOURNAMENT_ID_REQUIRED_BY_ELIGIBLE_CATEGORIES_AND_A_FILTER_ELSEWHERE)
    if where == "path":
        path_values[name] = value
    else:
        query[name] = value
    return client.request(method, path.format(**path_values), params=query, headers=headers)


def test_ids_outside_int4_are_rejected(client, account_headers):
    inputs = list(_id_inputs_from_openapi_so_new_routes_are_covered())
    not_rejected = []
    for method, path, name, where in inputs:
        admin_token_gets_403_there_before_the_422 = path.startswith("/api/v1/account/")
        headers = account_headers() if admin_token_gets_403_there_before_the_422 else None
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


CI_RULE = "El CI debe tener de 5 a 9 dígitos y, si corresponde, un complemento (ej. 1234567-1A)"
GRADES_LISTED = "Tiene que ser uno de: 'kup_10', 'kup_9'"
FORMAT_422_IN_SPANISH = [
    ("/api/v1/clubs", {}, ("body", "name"), "missing", "Falta este campo"),
    ("/api/v1/clubs", {"name": "x" * 121}, ("body", "name"), "string_too_long", "Puede tener hasta 120 caracteres"),
    ("/api/v1/clubs", {"name": 5}, ("body", "name"), "string_type", "Tiene que ser un texto"),
    ("/api/v1/clubs", None, ("body",), "missing", "Falta el cuerpo de la petición"),
    ("/api/v1/athletes", {**ATHLETE, "gender": "otro"}, ("body", "gender"), "enum",
     "Tiene que ser uno de: 'male' o 'female'"),
    ("/api/v1/athletes", {**ATHLETE, "ci": "12"}, ("body", "ci"), "value_error", CI_RULE),
    ("/api/v1/athletes", {**ATHLETE, "grade": "cinturon"}, ("body", "grade"), "enum", GRADES_LISTED),
    ("/api/v1/athletes", {**ATHLETE, "birth_date": "ayer"}, ("body", "birth_date"), "date_from_datetime_parsing",
     "Tiene que ser una fecha AAAA-MM-DD"),
    ("/api/v1/athletes", {**ATHLETE, "weight_kg": "mucho"}, ("body", "weight_kg"), "float_parsing",
     "Tiene que ser un número"),
    ("/api/v1/athletes", {**ATHLETE, "club_id": 1.5}, ("body", "club_id"), "int_from_float",
     "Tiene que ser un número entero"),
]


@pytest.mark.parametrize(("path", "body", "loc", "kind", "message"), FORMAT_422_IN_SPANISH)
def test_format_422_says_in_spanish_what_is_wrong_and_keeps_loc_and_type(client, club, path, body, loc, kind, message):
    if body is not None and "gender" in body:
        body = {**body, "club_id": body.get("club_id", club["id"])}

    resp = client.post(path, json=body)

    assert resp.status_code == 422
    [error] = [error for error in resp.json()["detail"] if tuple(error["loc"]) == loc]
    assert error["type"] == kind
    assert error["msg"].startswith(message)


def test_format_422_shows_limits_as_written_without_a_trailing_zero(client):
    duration = client.patch("/api/v1/tournaments/1", json={"match_duration_minutes": 61})
    weight = client.post("/api/v1/registrations/1/weigh-in", json={"weight_kg": 0})

    assert duration.json()["detail"][0]["msg"] == "Tiene que ser 60 o menos"
    assert weight.json()["detail"][0]["msg"] == "Tiene que ser mayor que 0"


def test_a_validation_error_without_spanish_text_keeps_the_original_message():
    assert spanish_message({"type": "uuid_parsing", "loc": ("body", "x"), "msg": "Input should be a valid UUID"}) == (
        "Input should be a valid UUID"
    )


BLANK_TEXTS = ["", "   "]
LEFT_BLANK = [
    ("post", "/api/v1/clubs", lambda ids, blank: {"name": blank}),
    ("patch", "/api/v1/clubs/{club}", lambda ids, blank: {"name": blank}),
    ("post", "/api/v1/athletes", lambda ids, blank: {**ATHLETE, "club_id": ids["club"], "name": blank}),
    ("patch", "/api/v1/athletes/{athlete}", lambda ids, blank: {"name": blank}),
    ("post", "/api/v1/tournaments", lambda ids, blank: {**TOURNAMENT, "name": blank}),
    ("post", "/api/v1/tournaments", lambda ids, blank: {**TOURNAMENT, "location": blank}),
    ("patch", "/api/v1/tournaments/{tournament}", lambda ids, blank: {"name": blank}),
    ("patch", "/api/v1/tournaments/{tournament}", lambda ids, blank: {"location": blank}),
    ("post", "/api/v1/tournaments/{tournament}/areas", lambda ids, blank: {"name": blank, "color": "#1E88E5"}),
]


def test_names_left_blank_or_only_spaces_are_422_and_not_saved(client, club, athlete, tournament):
    ids = {"club": club["id"], "athlete": athlete["id"], "tournament": tournament["id"]}

    not_rejected = [
        (method, path, blank, resp.status_code)
        for method, path, body in LEFT_BLANK
        for blank in BLANK_TEXTS
        if (resp := getattr(client, method)(path.format(**ids), json=body(ids, blank))).status_code != 422
        or resp.json()["detail"][0]["msg"] != "No puede quedar vacío"
    ]

    assert not_rejected == []
    assert [c["name"] for c in client.get("/api/v1/clubs").json()] == ["Dojang Central"]


def test_spaces_around_a_name_are_trimmed_so_they_do_not_make_a_second_club(client, club, athlete):
    assert client.post("/api/v1/clubs", json={"name": "  Dojang Central "}).status_code == 409

    renamed = client.patch(f"/api/v1/clubs/{club['id']}", json={"name": " Dojang Norte  "})
    athlete_renamed = client.patch(f"/api/v1/athletes/{athlete['id']}", json={"name": " Ana Rojas "})
    tournament = client.post("/api/v1/tournaments", json={**TOURNAMENT, "name": " Copa ", "location": " Sucre "})

    assert renamed.json()["name"] == "Dojang Norte"
    assert athlete_renamed.json()["name"] == "Ana Rojas"
    assert (tournament.json()["name"], tournament.json()["location"]) == ("Copa", "Sucre")


def test_a_route_that_does_not_exist_says_so_in_spanish(client, anon_client):
    for caller in (client, anon_client):
        resp = caller.get("/api/v1/clubes")

        assert resp.status_code == 404
        assert resp.json() == {"detail": "No existe esa ruta"}


def test_a_method_the_route_does_not_take_names_the_ones_it_does(client):
    resp = client.delete("/api/v1/clubs")

    assert resp.status_code == 405
    assert resp.headers["allow"] == "POST"
    assert resp.json() == {"detail": "Esta ruta no acepta DELETE; acepta POST"}


def test_a_missing_row_keeps_its_own_404_text(client):
    assert client.get("/api/v1/clubs/999").json() == {"detail": "Club no encontrado"}
