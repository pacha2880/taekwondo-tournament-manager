"""Tablas «Áreas y su borrado» y «Área de cada categoría y asignación de a muchas» de la 0.11.0 (docs/BACKLOG.md). El
número de cada test son las filas de su tabla; el caso 1 de «Áreas» lo cubre test_api_tournament_schedule.py."""

import pytest

from app.models import Match, MatchPhase
from tests.queue_scene import (
    areas_of,
    assert_contiguous,
    category_areas,
    champion_ids,
    create_exhibition,
    enroll_field,
    find_match,
    keys,
    queue_of,
)

STATES = ["draft", "registration_open", "weigh_in", "in_progress", "finished"]
AREA_3 = {"name": "Área 3", "color": "#FB8C00"}


def new_area(client, tournament_id, name="Área 3", color="#FB8C00"):
    resp = client.post(f"/api/v1/tournaments/{tournament_id}/areas", json={"name": name, "color": color})
    assert resp.status_code == 201, resp.json()
    return resp.json()


def assign(client, tournament_id, area_id, **selector):
    resp = client.put(f"/api/v1/tournaments/{tournament_id}/category-areas", json={"area_id": area_id, **selector})
    assert resp.status_code == 200, resp.json()
    return resp.json()


# Tabla «Áreas y su borrado»


def test_caso_3_las_areas_salen_ordenadas_por_id_y_son_publicas_salvo_en_draft(
    anon_client, client, draft_tournament, set_tournament_status
):
    url = f"/api/v1/tournaments/{draft_tournament['id']}/areas"
    areas = client.get(url).json()

    assert [a["id"] for a in areas] == sorted(a["id"] for a in areas)
    assert set(areas[0]) == {"id", "tournament_id", "name", "color"}
    assert areas[0]["tournament_id"] == draft_tournament["id"]
    assert client.get("/api/v1/tournaments/9999/areas").status_code == 404
    assert anon_client.get(url).status_code == 404
    set_tournament_status(client, draft_tournament["id"], "registration_open")
    assert anon_client.get(url).status_code == 200


def test_casos_4_y_9_se_crea_un_area_y_se_asignan_categorias_en_cualquier_estado(
    client, draft_tournament, set_tournament_status
):
    for number, status in enumerate(STATES, start=3):
        set_tournament_status(client, draft_tournament["id"], status)

        resp = client.post(
            f"/api/v1/tournaments/{draft_tournament['id']}/areas", json={"name": f"Área {number}", "color": "#FB8C00"}
        )

        assert resp.status_code == 201, status
        assert resp.json()["name"] == f"Área {number}" and resp.json()["tournament_id"] == draft_tournament["id"]
        assign(client, draft_tournament["id"], resp.json()["id"], gender="female")


def test_casos_4_y_9_sin_token_es_401_y_torneo_inexistente_404(anon_client, client):
    selector = {"area_id": None, "gender": "male"}

    assert anon_client.post("/api/v1/tournaments/1/areas", json=AREA_3).status_code == 401
    assert client.post("/api/v1/tournaments/9999/areas", json=AREA_3).status_code == 404
    assert anon_client.put("/api/v1/tournaments/1/category-areas", json=selector).status_code == 401
    assert client.put("/api/v1/tournaments/9999/category-areas", json=selector).status_code == 404


def test_casos_5_a_9_nombre_unico_por_torneo_cuerpo_valido_patch_parcial_y_borrado(client, draft_tournament):
    url = f"/api/v1/tournaments/{draft_tournament['id']}/areas"
    first, second = areas_of(client, draft_tournament["id"])
    other = client.post("/api/v1/tournaments", json={"name": "Otra", "date": "2026-11-20", "location": "X"}).json()

    # Caso 5: el nombre es único dentro de cada torneo, al crear y al renombrar.
    assert client.post(url, json={"name": first["name"], "color": "#FB8C00"}).status_code == 409
    assert client.patch(f"/api/v1/areas/{second['id']}", json={"name": first["name"]}).status_code == 409
    assert client.post(
        f"/api/v1/tournaments/{other['id']}/areas", json={"name": first["name"] + " bis", "color": "#FB8C00"}
    ).status_code == 201
    other_second = areas_of(client, other["id"])[1]
    assert client.patch(f"/api/v1/areas/{other_second['id']}", json={"name": "Área 1"}).status_code == 409
    assert client.post(f"/api/v1/tournaments/{other['id']}/areas", json=AREA_3).status_code == 201

    # Caso 6
    for body in (
        {"name": "Área 3", "color": "rojo"},
        {"name": "Área 3", "color": "#12345"},
        {"name": "", "color": "#FB8C00"},
        {"name": "x" * 61, "color": "#FB8C00"},
    ):
        assert client.post(url, json=body).status_code == 422, body

    # Caso 7
    renamed = client.patch(f"/api/v1/areas/{first['id']}", json={"name": "Principal"})
    recolored = client.patch(f"/api/v1/areas/{first['id']}", json={"color": "#000000"})
    assert renamed.status_code == 200 and renamed.json()["color"] == first["color"]
    assert recolored.json() == {**first, "name": "Principal", "color": "#000000"}
    assert client.patch("/api/v1/areas/9999", json={"name": "X"}).status_code == 404

    # Casos 8 y 9: se borra un área sin combates ni categorías, pero nunca la única.
    third = new_area(client, draft_tournament["id"])
    assert client.delete(f"/api/v1/areas/{third['id']}").status_code == 204
    assert client.delete(f"/api/v1/areas/{second['id']}").status_code == 204
    assert client.delete(f"/api/v1/areas/{first['id']}").status_code == 409
    assert [a["id"] for a in areas_of(client, draft_tournament["id"])] == [first["id"]]


def start_with(client, tournament, find_category, set_tournament_status, spec, areas_by_letter):
    """Inscribe, asigna el área de cada categoría y inicia. Devuelve {letra: categoría}."""
    categories = enroll_field(client, find_category, tournament["id"], spec)
    for letter, area_id in areas_by_letter.items():
        assign(client, tournament["id"], area_id, category_ids=[categories[letter]["id"]])
    set_tournament_status(client, tournament["id"], "in_progress")
    return categories


def test_casos_10_13_y_14_al_borrar_un_area_en_combate_bloquea_llamado_conserva_fase_y_terminado_queda_sin_area(
    client, tournament, find_category, set_tournament_status, score_rounds, db_session
):
    a1, a2 = areas_of(client, tournament["id"])
    categories = start_with(
        client, tournament, find_category, set_tournament_status, {"A": 4, "B": 2}, {"A": a1["id"], "B": a1["id"]}
    )
    before = queue_of(client, a1["id"])
    played = find_match(before, categories["A"], 1, 0)
    called = find_match(before, categories["A"], 1, 1)
    ready = find_match(before, categories["B"], 1)
    score_rounds(client, played["id"], (5, 0))

    blocked = client.delete(f"/api/v1/areas/{a1['id']}")

    assert blocked.status_code == 409  # caso 10
    assert keys(queue_of(client, a1["id"])) == keys(before)
    assert queue_of(client, a2["id"]) == []

    client.post(f"/api/v1/matches/{played['id']}/rounds", json={"round_number": 2, "red_points": 5, "blue_points": 0})
    for match_id, phase, red, blue in ((called["id"], MatchPhase.CALLED, True, False), (ready["id"], MatchPhase.READY, True, True)):
        match = db_session.get(Match, match_id)
        match.stored_phase, match.red_inspected, match.blue_inspected = phase, red, blue
    db_session.commit()

    assert client.delete(f"/api/v1/areas/{a1['id']}").status_code == 204

    moved = {m["id"]: m for m in queue_of(client, a2["id"])}
    # Caso 13: los llamados o listos conservan fase e inspección.
    assert (moved[called["id"]]["phase"], moved[called["id"]]["red_inspected"], moved[called["id"]]["blue_inspected"]) == ("called", True, False)
    assert (moved[ready["id"]]["phase"], moved[ready["id"]]["red_inspected"], moved[ready["id"]]["blue_inspected"]) == ("ready", True, True)
    assert find_match(list(moved.values()), categories["A"], 2)["phase"] == "pending"
    # Caso 14: el terminado queda sin área.
    match = client.get(f"/api/v1/matches/{played['id']}").json()
    assert (match["status"], match["area_id"], match["queue_position"]) == ("finished", None, None)
    assert played["id"] not in moved


def test_caso_11_al_borrar_un_area_cada_categoria_va_al_area_de_menor_carga(
    client, tournament, find_category, set_tournament_status
):
    a1, a2 = areas_of(client, tournament["id"])
    a3 = new_area(client, tournament["id"])
    # X e Y: 2 combates cada una (r1 real y final), en A1; W: 3 combates en A2; V: 1 en A3.
    categories = start_with(
        client, tournament, find_category, set_tournament_status,
        {"A": 3, "B": 3, "C": 4, "D": 2},
        {"A": a1["id"], "B": a1["id"], "C": a2["id"], "D": a3["id"]},
    )
    x, y = sorted((categories["A"], categories["B"]), key=lambda c: c["id"])
    w, v = categories["C"], categories["D"]
    assert [(m["category_id"], m["round_number"]) for m in queue_of(client, a1["id"])] == [
        (x["id"], 1), (y["id"], 1), (x["id"], 2), (y["id"], 2)
    ]

    resp = client.delete(f"/api/v1/areas/{a1['id']}")

    assert resp.status_code == 204
    in_a3 = queue_of(client, a3["id"])
    in_a2 = queue_of(client, a2["id"])
    assert [(m["category_id"], m["round_number"]) for m in in_a3] == [(v["id"], 1), (x["id"], 1), (x["id"], 2)]
    assert [m["category_id"] for m in in_a2] == [w["id"]] * 3 + [y["id"]] * 2
    assert_contiguous(in_a3)
    assert_contiguous(in_a2)
    areas = category_areas(client, tournament["id"])
    assert (areas[x["id"]], areas[y["id"]]) == (a3["id"], a2["id"])


def test_caso_12_una_llave_de_exhibicion_pendiente_se_mueve_entera(
    client, tournament, find_category, set_tournament_status
):
    a1, a2 = areas_of(client, tournament["id"])
    a3 = new_area(client, tournament["id"])
    categories = enroll_field(client, find_category, tournament["id"], {"A": 1, "B": 1, "C": 1, "D": 4})
    assign(client, tournament["id"], a2["id"], category_ids=[categories["D"]["id"]])
    set_tournament_status(client, tournament["id"], "in_progress")
    exhibition = create_exhibition(client, tournament["id"], champion_ids(client, tournament["id"])[:2], area_id=a1["id"])

    assert client.delete(f"/api/v1/areas/{a1['id']}").status_code == 204

    queue = queue_of(client, a3["id"])
    assert [m["bracket_id"] for m in queue] == [exhibition["id"]]
    assert_contiguous(queue)


def test_caso_15_antes_de_iniciar_las_categorias_asignadas_quedan_sin_area_y_se_reparten_al_iniciar(
    client, tournament, find_category, set_tournament_status
):
    a1, a2 = areas_of(client, tournament["id"])
    categories = enroll_field(client, find_category, tournament["id"], {"A": 4})
    assign(client, tournament["id"], a1["id"], category_ids=[categories["A"]["id"]])

    assert client.delete(f"/api/v1/areas/{a1['id']}").status_code == 204
    assert category_areas(client, tournament["id"])[categories["A"]["id"]] is None

    set_tournament_status(client, tournament["id"], "in_progress")

    assert category_areas(client, tournament["id"])[categories["A"]["id"]] == a2["id"]
    assert len(queue_of(client, a2["id"])) == 3


# Tabla «Área de cada categoría y asignación de a muchas»


def test_casos_1_a_6_y_8_se_asigna_por_division_genero_filtros_combinados_o_ids_y_null_quita_el_area(
    client, draft_tournament
):
    tournament_id = draft_tournament["id"]
    a1, a2 = areas_of(client, tournament_id)
    structure = client.get(f"/api/v1/tournaments/{tournament_id}/category-structure").json()
    division = {d["name"]: d["id"] for d in structure["age_divisions"]}

    def listed():
        return client.get("/api/v1/categories", params={"tournament_id": tournament_id}).json()

    categories = listed()
    assert categories and all(c["area_id"] is None for c in categories)  # caso 1

    changed = assign(client, tournament_id, a1["id"], age_division_id=division["Cadete"])  # caso 2
    cadets = {c["id"] for c in categories if c["age_label"] == "Cadete"}
    assert cadets and {c["id"] for c in changed} == cadets
    assert {c["id"] for c in listed() if c["area_id"] == a1["id"]} == cadets

    assign(client, tournament_id, a2["id"], gender="female")  # caso 3
    assert all((c["area_id"] == a2["id"]) == (c["gender"] == "female") for c in listed())

    # Caso 8: con null quedan sin área; caso 6: `category_ids` vacío con un filtro usa el filtro.
    cleared = assign(client, tournament_id, None, gender="male")
    assert cleared and all(c["area_id"] is None for c in cleared)
    by_filter = assign(client, tournament_id, None, category_ids=[], gender="female")
    assert by_filter and all(c["gender"] == "female" for c in by_filter)
    assert set(category_areas(client, tournament_id).values()) == {None}

    assign(client, tournament_id, a2["id"], age_division_id=division["Junior"], gender="male")  # caso 4
    chosen = {c["id"] for c in listed() if c["area_id"] == a2["id"]}
    assert chosen == {c["id"] for c in categories if c["age_label"] == "Junior" and c["gender"] == "male"} and chosen

    ids = [categories[3]["id"], categories[7]["id"]]  # caso 5
    changed = assign(client, tournament_id, a1["id"], category_ids=ids)
    assert {c["id"] for c in changed} == set(ids)
    assert {c["id"] for c in listed() if c["area_id"] == a1["id"]} == set(ids)


def test_casos_6_y_7_sin_selector_con_los_dos_o_con_ids_ajenos_es_422_y_no_cambia_nada(client, draft_tournament):
    a1, _ = areas_of(client, draft_tournament["id"])
    other = client.post("/api/v1/tournaments", json={"name": "Otra", "date": "2026-11-20", "location": "X"}).json()
    foreign_area = areas_of(client, other["id"])[0]
    foreign_category = client.get("/api/v1/categories", params={"tournament_id": other["id"]}).json()[0]
    foreign_division = client.get(f"/api/v1/tournaments/{other['id']}/category-structure").json()["age_divisions"][0]
    own_category = client.get("/api/v1/categories", params={"tournament_id": draft_tournament["id"]}).json()[0]
    url = f"/api/v1/tournaments/{draft_tournament['id']}/category-areas"

    bodies = [
        {"area_id": a1["id"]},
        {"area_id": a1["id"], "category_ids": []},
        {"area_id": a1["id"], "category_ids": [1], "gender": "male"},
        {"area_id": a1["id"], "category_ids": [1], "age_division_id": 1},
        {"area_id": a1["id"], "category_ids": [own_category["id"], 99999]},
        {"area_id": a1["id"], "category_ids": [own_category["id"], foreign_category["id"]]},
        {"area_id": a1["id"], "age_division_id": foreign_division["id"]},
        {"area_id": 99999, "category_ids": [own_category["id"]]},
        {"area_id": foreign_area["id"], "category_ids": [own_category["id"]]},
    ]

    assert [client.put(url, json=body).status_code for body in bodies] == [422] * len(bodies)
    assert set(category_areas(client, draft_tournament["id"]).values()) == {None}


def queue_scene(client, tournament, find_category, set_tournament_status, x_count=3):
    """X en A1 con la cola de A1 (x1, z1, x2) y la de A2 (w1); con `x_count=4`, X tiene dos combates en la ronda 1."""
    a1, a2 = areas_of(client, tournament["id"])
    categories = enroll_field(client, find_category, tournament["id"], {"A": x_count, "B": 2, "C": 2})
    # La cola de A1 va por ronda y después por orden de categoría: x1 (ronda 1), z1 (ronda 1), x2 (final de X).
    x, z = categories["A"], categories["B"]
    assert x["id"] < z["id"], "la escena supone que A va antes que B en `GET /categories`"
    assign(client, tournament["id"], a1["id"], category_ids=[x["id"], z["id"]])
    assign(client, tournament["id"], a2["id"], category_ids=[categories["C"]["id"]])
    set_tournament_status(client, tournament["id"], "in_progress")
    return a1, a2, x, z, categories["C"]


def test_casos_10_y_13_en_curso_los_pendientes_pasan_al_final_de_la_nueva_area_y_la_misma_area_no_cambia_nada(
    client, tournament, find_category, set_tournament_status
):
    a1, a2, x, z, w = queue_scene(client, tournament, find_category, set_tournament_status)
    assert [(m["category_id"], m["round_number"]) for m in queue_of(client, a1["id"])] == [(x["id"], 1), (z["id"], 1), (x["id"], 2)]
    before = keys(queue_of(client, a1["id"]))

    assert assign(client, tournament["id"], a1["id"], category_ids=[x["id"]]) == []  # caso 13
    assert keys(queue_of(client, a1["id"])) == before

    changed = assign(client, tournament["id"], a2["id"], category_ids=[x["id"]])

    assert [c["id"] for c in changed] == [x["id"]]
    assert [(m["category_id"], m["round_number"]) for m in queue_of(client, a1["id"])] == [(z["id"], 1)]
    in_a2 = queue_of(client, a2["id"])
    assert [(m["category_id"], m["round_number"]) for m in in_a2] == [(w["id"], 1), (x["id"], 1), (x["id"], 2)]
    assert_contiguous(in_a2)
    assert_contiguous(queue_of(client, a1["id"]))


def test_casos_11_y_12_un_combate_en_combate_o_terminado_se_queda_en_su_area(
    client, tournament, find_category, set_tournament_status, score_rounds
):
    a1, a2, x, z, w = queue_scene(client, tournament, find_category, set_tournament_status, x_count=4)
    queue = queue_of(client, a1["id"])
    finished, fighting = find_match(queue, x, 1, 0), find_match(queue, x, 1, 1)
    score_rounds(client, finished["id"], (5, 0), (5, 0))
    score_rounds(client, fighting["id"], (5, 0))

    assign(client, tournament["id"], a2["id"], category_ids=[x["id"]])

    in_a1 = queue_of(client, a1["id"])
    assert [(m["id"], m["status"]) for m in in_a1 if m["category_id"] == x["id"]] == [
        (finished["id"], "finished"), (fighting["id"], "pending")
    ]
    assert [m["category_id"] for m in in_a1] == [x["id"], x["id"], z["id"]]
    assert_contiguous(in_a1)
    assert [(m["category_id"], m["round_number"]) for m in queue_of(client, a2["id"])] == [(w["id"], 1), (x["id"], 2)]
