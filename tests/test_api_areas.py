"""Tablas «Áreas y su borrado» y «Área de cada categoría y asignación de a muchas» de la 0.11.0 (docs/BACKLOG.md). El
número de cada test es la fila de su tabla; el caso 1 de «Áreas» lo cubre test_api_tournament_schedule.py."""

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


def new_area(client, tournament_id, name="Área 3", color="#FB8C00"):
    resp = client.post(f"/api/v1/tournaments/{tournament_id}/areas", json={"name": name, "color": color})
    assert resp.status_code == 201, resp.json()
    return resp.json()


def assign(client, tournament_id, area_id, **selector):
    resp = client.put(f"/api/v1/tournaments/{tournament_id}/category-areas", json={"area_id": area_id, **selector})
    assert resp.status_code == 200, resp.json()
    return resp.json()


# Tabla «Áreas y su borrado»


def test_caso_3_las_areas_salen_ordenadas_por_id_con_sus_campos(client, draft_tournament):
    areas = client.get(f"/api/v1/tournaments/{draft_tournament['id']}/areas").json()

    assert [a["id"] for a in areas] == sorted(a["id"] for a in areas)
    assert set(areas[0]) == {"id", "tournament_id", "name", "color"}
    assert areas[0]["tournament_id"] == draft_tournament["id"]


def test_caso_3_es_publico_salvo_en_draft_sin_token(anon_client, client, draft_tournament, set_tournament_status):
    url = f"/api/v1/tournaments/{draft_tournament['id']}/areas"
    assert anon_client.get(url).status_code == 404
    set_tournament_status(client, draft_tournament["id"], "registration_open")

    assert anon_client.get(url).status_code == 200


def test_caso_3_un_torneo_inexistente_es_404(client):
    assert client.get("/api/v1/tournaments/9999/areas").status_code == 404


@pytest.mark.parametrize("status", STATES)
def test_caso_4_se_crea_un_area_en_cualquier_estado(client, draft_tournament, set_tournament_status, status):
    set_tournament_status(client, draft_tournament["id"], status)

    resp = client.post(
        f"/api/v1/tournaments/{draft_tournament['id']}/areas", json={"name": "Área 3", "color": "#FB8C00"}
    )

    assert resp.status_code == 201
    assert resp.json()["name"] == "Área 3" and resp.json()["tournament_id"] == draft_tournament["id"]


def test_caso_4_sin_token_es_401_y_torneo_inexistente_404(anon_client, client):
    body = {"name": "Área 3", "color": "#FB8C00"}

    assert anon_client.post("/api/v1/tournaments/1/areas", json=body).status_code == 401
    assert client.post("/api/v1/tournaments/9999/areas", json=body).status_code == 404


def test_caso_5_un_nombre_repetido_es_409_al_crear_y_al_renombrar(client, draft_tournament):
    areas = areas_of(client, draft_tournament["id"])

    created = client.post(
        f"/api/v1/tournaments/{draft_tournament['id']}/areas", json={"name": areas[0]["name"], "color": "#FB8C00"}
    )
    renamed = client.patch(f"/api/v1/areas/{areas[1]['id']}", json={"name": areas[0]["name"]})

    assert created.status_code == 409 and renamed.status_code == 409


def test_caso_5_el_mismo_nombre_en_otro_torneo_es_valido(client, draft_tournament):
    other = client.post("/api/v1/tournaments", json={"name": "Otra", "date": "2026-11-20", "location": "X"}).json()
    name = areas_of(client, draft_tournament["id"])[0]["name"]

    resp = client.post(f"/api/v1/tournaments/{other['id']}/areas", json={"name": name + " bis", "color": "#FB8C00"})
    same_name_other_tournament = client.patch(
        f"/api/v1/areas/{areas_of(client, other['id'])[1]['id']}", json={"name": "Área 1"}
    )

    assert resp.status_code == 201
    assert same_name_other_tournament.status_code == 409  # su propio torneo ya tiene «Área 1»
    assert client.post(
        f"/api/v1/tournaments/{other['id']}/areas", json={"name": "Área 3", "color": "#FB8C00"}
    ).status_code == 201
    assert client.post(
        f"/api/v1/tournaments/{draft_tournament['id']}/areas", json={"name": "Área 3", "color": "#FB8C00"}
    ).status_code == 201


@pytest.mark.parametrize(
    "body",
    [
        {"name": "Área 3", "color": "rojo"},
        {"name": "Área 3", "color": "#12345"},
        {"name": "", "color": "#FB8C00"},
        {"name": "x" * 61, "color": "#FB8C00"},
    ],
)
def test_caso_6_un_cuerpo_invalido_es_422(client, draft_tournament, body):
    assert client.post(f"/api/v1/tournaments/{draft_tournament['id']}/areas", json=body).status_code == 422


def test_caso_7_el_patch_cambia_solo_lo_que_se_envia(client, draft_tournament):
    area = areas_of(client, draft_tournament["id"])[0]

    renamed = client.patch(f"/api/v1/areas/{area['id']}", json={"name": "Principal"})
    recolored = client.patch(f"/api/v1/areas/{area['id']}", json={"color": "#000000"})

    assert renamed.status_code == 200 and renamed.json()["color"] == area["color"]
    assert recolored.json() == {**area, "name": "Principal", "color": "#000000"}


def test_caso_7_un_area_inexistente_es_404(client):
    assert client.patch("/api/v1/areas/9999", json={"name": "X"}).status_code == 404


def test_caso_8_se_borra_un_area_sin_combates_ni_categorias(client, draft_tournament):
    area = new_area(client, draft_tournament["id"])

    assert client.delete(f"/api/v1/areas/{area['id']}").status_code == 204
    assert area["id"] not in [a["id"] for a in areas_of(client, draft_tournament["id"])]


def test_caso_9_no_se_borra_la_unica_area(client, draft_tournament):
    first, second = areas_of(client, draft_tournament["id"])
    assert client.delete(f"/api/v1/areas/{second['id']}").status_code == 204

    resp = client.delete(f"/api/v1/areas/{first['id']}")

    assert resp.status_code == 409
    assert len(areas_of(client, draft_tournament["id"])) == 1


def start_with(client, tournament, find_category, set_tournament_status, spec, areas_by_letter):
    """Inscribe, asigna el área de cada categoría y inicia. Devuelve {letra: categoría}."""
    categories = enroll_field(client, find_category, tournament["id"], spec)
    for letter, area_id in areas_by_letter.items():
        assign(client, tournament["id"], area_id, category_ids=[categories[letter]["id"]])
    set_tournament_status(client, tournament["id"], "in_progress")
    return categories


def test_caso_10_un_combate_en_combate_impide_borrar_el_area(
    client, tournament, find_category, set_tournament_status, score_rounds
):
    a1, a2 = areas_of(client, tournament["id"])
    categories = start_with(client, tournament, find_category, set_tournament_status, {"A": 4}, {"A": a1["id"]})
    before = queue_of(client, a1["id"])
    fighting = find_match(before, categories["A"], 1, 0)
    score_rounds(client, fighting["id"], (5, 0))

    resp = client.delete(f"/api/v1/areas/{a1['id']}")

    assert resp.status_code == 409
    assert keys(queue_of(client, a1["id"])) == keys(before)
    assert queue_of(client, a2["id"]) == []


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


def test_caso_13_los_combates_llamados_o_listos_conservan_fase_e_inspeccion(
    client, tournament, find_category, set_tournament_status, db_session
):
    a1, a2 = areas_of(client, tournament["id"])
    categories = start_with(client, tournament, find_category, set_tournament_status, {"A": 4}, {"A": a1["id"]})
    queue = queue_of(client, a1["id"])
    called, ready = queue[0], queue[1]
    for match_id, phase, red, blue in ((called["id"], MatchPhase.CALLED, True, False), (ready["id"], MatchPhase.READY, True, True)):
        match = db_session.get(Match, match_id)
        match.stored_phase, match.red_inspected, match.blue_inspected = phase, red, blue
    db_session.commit()

    assert client.delete(f"/api/v1/areas/{a1['id']}").status_code == 204

    moved = {m["id"]: m for m in queue_of(client, a2["id"])}
    assert (moved[called["id"]]["phase"], moved[called["id"]]["red_inspected"], moved[called["id"]]["blue_inspected"]) == ("called", True, False)
    assert (moved[ready["id"]]["phase"], moved[ready["id"]]["red_inspected"], moved[ready["id"]]["blue_inspected"]) == ("ready", True, True)
    assert find_match(list(moved.values()), categories["A"], 2)["phase"] == "pending"


def test_caso_14_los_terminados_quedan_sin_area(
    client, tournament, find_category, set_tournament_status, score_rounds, db_session
):
    a1, a2 = areas_of(client, tournament["id"])
    categories = start_with(client, tournament, find_category, set_tournament_status, {"A": 2, "B": 4}, {"A": a1["id"], "B": a1["id"]})
    played = next(m for m in queue_of(client, a1["id"]) if m["category_id"] == categories["A"]["id"])
    score_rounds(client, played["id"], (5, 0), (5, 0))

    assert client.delete(f"/api/v1/areas/{a1['id']}").status_code == 204

    match = client.get(f"/api/v1/matches/{played['id']}").json()
    assert (match["status"], match["area_id"], match["queue_position"]) == ("finished", None, None)
    assert played["id"] not in [m["id"] for m in queue_of(client, a2["id"])]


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


def test_caso_1_cada_categoria_trae_area_id_nulo_por_defecto(client, draft_tournament):
    categories = client.get("/api/v1/categories", params={"tournament_id": draft_tournament["id"]}).json()

    assert categories and all(c["area_id"] is None for c in categories)


def test_caso_2_por_division_de_edad_quedan_todas_sus_categorias(client, draft_tournament):
    a1, _ = areas_of(client, draft_tournament["id"])
    division_id = next(
        d["id"] for d in client.get(f"/api/v1/tournaments/{draft_tournament['id']}/category-structure").json()["age_divisions"]
        if d["name"] == "Cadete"
    )

    changed = assign(client, draft_tournament["id"], a1["id"], age_division_id=division_id)

    categories = client.get("/api/v1/categories", params={"tournament_id": draft_tournament["id"]}).json()
    cadets = {c["id"] for c in categories if c["age_label"] == "Cadete"}
    assert cadets and {c["id"] for c in changed} == cadets
    assert {c["id"] for c in categories if c["area_id"] == a1["id"]} == cadets


def test_caso_3_por_genero(client, draft_tournament):
    _, a2 = areas_of(client, draft_tournament["id"])

    assign(client, draft_tournament["id"], a2["id"], gender="female")

    categories = client.get("/api/v1/categories", params={"tournament_id": draft_tournament["id"]}).json()
    assert all((c["area_id"] == a2["id"]) == (c["gender"] == "female") for c in categories)


def test_caso_4_los_filtros_se_combinan_con_y(client, draft_tournament):
    _, a2 = areas_of(client, draft_tournament["id"])
    structure = client.get(f"/api/v1/tournaments/{draft_tournament['id']}/category-structure").json()
    junior = next(d["id"] for d in structure["age_divisions"] if d["name"] == "Junior")

    assign(client, draft_tournament["id"], a2["id"], age_division_id=junior, gender="male")

    categories = client.get("/api/v1/categories", params={"tournament_id": draft_tournament["id"]}).json()
    chosen = {c["id"] for c in categories if c["area_id"] == a2["id"]}
    assert chosen == {c["id"] for c in categories if c["age_label"] == "Junior" and c["gender"] == "male"} and chosen


def test_caso_5_por_ids_solo_esas(client, draft_tournament):
    a1, _ = areas_of(client, draft_tournament["id"])
    categories = client.get("/api/v1/categories", params={"tournament_id": draft_tournament["id"]}).json()
    ids = [categories[3]["id"], categories[7]["id"]]

    changed = assign(client, draft_tournament["id"], a1["id"], category_ids=ids)

    assert {c["id"] for c in changed} == set(ids)
    after = client.get("/api/v1/categories", params={"tournament_id": draft_tournament["id"]}).json()
    assert {c["id"] for c in after if c["area_id"] == a1["id"]} == set(ids)


@pytest.mark.parametrize(
    "selector",
    [{}, {"category_ids": []}, {"category_ids": [1], "gender": "male"}, {"category_ids": [1], "age_division_id": 1}],
)
def test_caso_6_sin_selector_o_con_los_dos_es_422_y_no_cambia_nada(client, draft_tournament, selector):
    a1, _ = areas_of(client, draft_tournament["id"])

    resp = client.put(
        f"/api/v1/tournaments/{draft_tournament['id']}/category-areas", json={"area_id": a1["id"], **selector}
    )

    assert resp.status_code == 422
    assert set(category_areas(client, draft_tournament["id"]).values()) == {None}


def test_caso_6_category_ids_vacio_con_un_filtro_usa_el_filtro(client, draft_tournament):
    a1, _ = areas_of(client, draft_tournament["id"])

    changed = assign(client, draft_tournament["id"], a1["id"], category_ids=[], gender="female")

    assert changed and all(c["gender"] == "female" for c in changed)


def test_caso_7_ids_inexistentes_o_de_otro_torneo_son_422_y_no_cambian_nada(client, draft_tournament):
    a1, _ = areas_of(client, draft_tournament["id"])
    other = client.post("/api/v1/tournaments", json={"name": "Otra", "date": "2026-11-20", "location": "X"}).json()
    foreign_area = areas_of(client, other["id"])[0]
    foreign_category = client.get("/api/v1/categories", params={"tournament_id": other["id"]}).json()[0]
    foreign_division = client.get(f"/api/v1/tournaments/{other['id']}/category-structure").json()["age_divisions"][0]
    own_category = client.get("/api/v1/categories", params={"tournament_id": draft_tournament["id"]}).json()[0]
    url = f"/api/v1/tournaments/{draft_tournament['id']}/category-areas"

    bodies = [
        {"area_id": a1["id"], "category_ids": [own_category["id"], 99999]},
        {"area_id": a1["id"], "category_ids": [own_category["id"], foreign_category["id"]]},
        {"area_id": a1["id"], "age_division_id": foreign_division["id"]},
        {"area_id": 99999, "category_ids": [own_category["id"]]},
        {"area_id": foreign_area["id"], "category_ids": [own_category["id"]]},
    ]

    assert [client.put(url, json=body).status_code for body in bodies] == [422] * 5
    assert set(category_areas(client, draft_tournament["id"]).values()) == {None}


def test_caso_8_con_null_las_categorias_quedan_sin_area(client, draft_tournament):
    a1, _ = areas_of(client, draft_tournament["id"])
    assign(client, draft_tournament["id"], a1["id"], gender="male")

    changed = assign(client, draft_tournament["id"], None, gender="male")

    assert changed and all(c["area_id"] is None for c in changed)
    assert set(category_areas(client, draft_tournament["id"]).values()) == {None}


@pytest.mark.parametrize("status", STATES)
def test_caso_9_se_asigna_en_cualquier_estado(client, draft_tournament, set_tournament_status, status):
    set_tournament_status(client, draft_tournament["id"], status)
    a1, _ = areas_of(client, draft_tournament["id"])

    assign(client, draft_tournament["id"], a1["id"], gender="female")


def test_caso_9_sin_token_es_401_y_torneo_inexistente_404(anon_client, client):
    body = {"area_id": None, "gender": "male"}

    assert anon_client.put("/api/v1/tournaments/1/category-areas", json=body).status_code == 401
    assert client.put("/api/v1/tournaments/9999/category-areas", json=body).status_code == 404


def queue_scene(client, tournament, find_category, set_tournament_status):
    """X en A1 con la cola de A1 (x1, z1, x2) y la de A2 (w1)."""
    a1, a2 = areas_of(client, tournament["id"])
    categories = enroll_field(client, find_category, tournament["id"], {"A": 3, "B": 2, "C": 2})
    # La cola de A1 va por ronda y después por orden de categoría: x1 (ronda 1), z1 (ronda 1), x2 (final de X).
    x, z = categories["A"], categories["B"]
    assert x["id"] < z["id"], "la escena supone que A va antes que B en `GET /categories`"
    assign(client, tournament["id"], a1["id"], category_ids=[x["id"], z["id"]])
    assign(client, tournament["id"], a2["id"], category_ids=[categories["C"]["id"]])
    set_tournament_status(client, tournament["id"], "in_progress")
    return a1, a2, x, z, categories["C"]


def test_caso_10_en_curso_los_pendientes_pasan_al_final_de_la_nueva_area(
    client, tournament, find_category, set_tournament_status
):
    a1, a2, x, z, w = queue_scene(client, tournament, find_category, set_tournament_status)
    assert [(m["category_id"], m["round_number"]) for m in queue_of(client, a1["id"])] == [(x["id"], 1), (z["id"], 1), (x["id"], 2)]

    changed = assign(client, tournament["id"], a2["id"], category_ids=[x["id"]])

    assert [c["id"] for c in changed] == [x["id"]]
    assert [(m["category_id"], m["round_number"]) for m in queue_of(client, a1["id"])] == [(z["id"], 1)]
    in_a2 = queue_of(client, a2["id"])
    assert [(m["category_id"], m["round_number"]) for m in in_a2] == [(w["id"], 1), (x["id"], 1), (x["id"], 2)]
    assert_contiguous(in_a2)
    assert_contiguous(queue_of(client, a1["id"]))


def test_caso_11_un_combate_en_combate_se_queda_en_su_area(
    client, tournament, find_category, set_tournament_status, score_rounds
):
    a1, a2, x, z, w = queue_scene(client, tournament, find_category, set_tournament_status)
    x1 = find_match(queue_of(client, a1["id"]), x, 1)
    score_rounds(client, x1["id"], (5, 0))

    assign(client, tournament["id"], a2["id"], category_ids=[x["id"]])

    assert [(m["category_id"], m["round_number"]) for m in queue_of(client, a1["id"])] == [(x["id"], 1), (z["id"], 1)]
    assert [(m["category_id"], m["round_number"]) for m in queue_of(client, a2["id"])] == [(w["id"], 1), (x["id"], 2)]


def test_caso_12_un_combate_terminado_se_queda_en_su_area(
    client, tournament, find_category, set_tournament_status, score_rounds
):
    a1, a2, x, z, w = queue_scene(client, tournament, find_category, set_tournament_status)
    x1 = find_match(queue_of(client, a1["id"]), x, 1)
    score_rounds(client, x1["id"], (5, 0), (5, 0))

    assign(client, tournament["id"], a2["id"], category_ids=[x["id"]])

    in_a1 = queue_of(client, a1["id"])
    assert [(m["category_id"], m["round_number"], m["status"]) for m in in_a1] == [(x["id"], 1, "finished"), (z["id"], 1, "pending")]
    assert_contiguous(in_a1)
    assert [(m["category_id"], m["round_number"]) for m in queue_of(client, a2["id"])] == [(w["id"], 1), (x["id"], 2)]


def test_caso_13_asignar_el_area_que_ya_tiene_no_cambia_la_cola(client, tournament, find_category, set_tournament_status):
    a1, a2, x, z, w = queue_scene(client, tournament, find_category, set_tournament_status)
    before = keys(queue_of(client, a1["id"]))

    changed = assign(client, tournament["id"], a1["id"], category_ids=[x["id"]])

    assert changed == []
    assert keys(queue_of(client, a1["id"])) == before
