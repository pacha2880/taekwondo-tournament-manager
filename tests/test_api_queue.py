"""Tablas «Reparto al iniciar», «Exhibición en la cola» y «Mover y reordenar» de la 0.11.0 (docs/BACKLOG.md). El número
de cada test es la fila de su tabla; la fila 11 de «Mover y reordenar» está en tests/chaos/test_concurrent_queue.py."""

import pytest
from sqlalchemy import select

from app.models import Match, MatchPhase, Registration, WeighInStatus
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


def assign(client, tournament_id, area_id, *categories):
    resp = client.put(
        f"/api/v1/tournaments/{tournament_id}/category-areas",
        json={"area_id": area_id, "category_ids": [c["id"] for c in categories]},
    )
    assert resp.status_code == 200, resp.json()


# Tabla «Reparto al iniciar y orden por fase de la llave»


def test_caso_1_la_categoria_con_area_pelea_entera_en_ella(client, tournament, find_category, set_tournament_status):
    a1, a2 = areas_of(client, tournament["id"])
    categories = enroll_field(client, find_category, tournament["id"], {"A": 4, "B": 4})
    assign(client, tournament["id"], a2["id"], categories["A"])
    set_tournament_status(client, tournament["id"], "in_progress")

    in_a2 = queue_of(client, a2["id"])

    assert {m["category_id"] for m in in_a2} >= {categories["A"]["id"]}
    assert sum(m["category_id"] == categories["A"]["id"] for m in in_a2) == 3
    assert not [m for m in queue_of(client, a1["id"]) if m["category_id"] == categories["A"]["id"]]


def test_caso_2_pases_directos_y_combates_que_nacen_terminados_no_entran(
    client, tournament, find_category, set_tournament_status, db_session
):
    categories = enroll_field(client, find_category, tournament["id"], {"A": 3, "B": 2})
    set_tournament_status(client, tournament["id"], "weigh_in")
    rejected = db_session.scalars(
        select(Registration).where(Registration.category_id == categories["B"]["id"])
    ).first()
    rejected.weigh_in_status = WeighInStatus.DISQUALIFIED
    db_session.commit()

    set_tournament_status(client, tournament["id"], "in_progress")

    matches = db_session.scalars(select(Match)).all()
    assert {m.status.value for m in matches} >= {"bye", "walkover", "pending"}
    for match in matches:
        in_queue = match.status.value == "pending"
        assert (match.area_id is not None) == in_queue and (match.queue_position is not None) == in_queue


def test_caso_3_los_combates_de_rondas_posteriores_entran_desde_el_sorteo(
    client, tournament, find_category, set_tournament_status
):
    a1, a2 = areas_of(client, tournament["id"])
    categories = enroll_field(client, find_category, tournament["id"], {"A": 4})
    set_tournament_status(client, tournament["id"], "in_progress")

    queue = queue_of(client, a1["id"]) + queue_of(client, a2["id"])

    final = find_match(queue, categories["A"], 2)
    assert final["athlete_red_id"] is None and final["athlete_blue_id"] is None


def test_caso_4_las_categorias_sin_area_se_reparten_equilibrando_la_carga(
    client, tournament, find_category, set_tournament_status
):
    a1, a2 = areas_of(client, tournament["id"])
    categories = enroll_field(client, find_category, tournament["id"], {"A": 4, "B": 8, "C": 4, "D": 2})
    x, z, w, v = (categories[letter] for letter in "ABCD")
    assign(client, tournament["id"], a1["id"], x)

    set_tournament_status(client, tournament["id"], "in_progress")

    assigned = category_areas(client, tournament["id"])
    assert (assigned[x["id"]], assigned[z["id"]], assigned[w["id"]], assigned[v["id"]]) == (
        a1["id"], a2["id"], a1["id"], a1["id"]
    )


def test_caso_5_las_categorias_sin_llave_no_suman_ni_cambian(client, tournament, find_category, set_tournament_status):
    a1, a2 = areas_of(client, tournament["id"])
    categories = enroll_field(client, find_category, tournament["id"], {"A": 1, "B": 4, "C": 2})
    festival = next(
        c for c in client.get("/api/v1/categories", params={"tournament_id": tournament["id"]}).json() if c["is_festival"]
    )

    set_tournament_status(client, tournament["id"], "in_progress")

    assigned = category_areas(client, tournament["id"])
    assert assigned[categories["A"]["id"]] is None and assigned[festival["id"]] is None
    # B (3 combates) y C (1) se reparten solas; A y Festival no pesan en la carga.
    assert (assigned[categories["B"]["id"]], assigned[categories["C"]["id"]]) == (a1["id"], a2["id"])


def test_caso_6_la_cola_va_por_fase_de_la_llave_desde_la_primera_ronda(
    client, tournament, find_category, set_tournament_status
):
    a1, a2 = areas_of(client, tournament["id"])
    categories = enroll_field(client, find_category, tournament["id"], {"A": 4, "B": 5})
    x, y = sorted(categories.values(), key=lambda c: c["id"])
    assign(client, tournament["id"], a1["id"], x, y)

    set_tournament_status(client, tournament["id"], "in_progress")

    queue = queue_of(client, a1["id"])
    by_phase = [(m["category_id"], m["round_number"]) for m in queue]
    assert by_phase == [(x["id"], 1), (x["id"], 1), (y["id"], 1), (x["id"], 2), (y["id"], 2), (y["id"], 2), (y["id"], 3)]
    assert [m["slot"] for m in queue if m["category_id"] == x["id"] and m["round_number"] == 1] == [0, 1]
    assert [m["slot"] for m in queue if m["category_id"] == y["id"] and m["round_number"] == 2] == [0, 1]


def test_caso_7_la_cola_queda_numerada_de_1_a_n_y_sin_fase_avanzada(
    client, tournament, find_category, set_tournament_status
):
    areas = areas_of(client, tournament["id"])
    enroll_field(client, find_category, tournament["id"], {"A": 4, "B": 8, "C": 5})
    set_tournament_status(client, tournament["id"], "in_progress")

    queues = [queue_of(client, area["id"]) for area in areas]

    assert sum(len(q) for q in queues) == 3 + 7 + 4
    for queue in queues:
        assert_contiguous(queue)
        assert {(m["phase"], m["red_inspected"], m["blue_inspected"]) for m in queue} <= {("pending", False, False)}


def test_caso_8_un_area_sin_categorias_tiene_la_cola_vacia(client, tournament, find_category, set_tournament_status):
    a1, a2 = areas_of(client, tournament["id"])
    categories = enroll_field(client, find_category, tournament["id"], {"A": 4})
    assign(client, tournament["id"], a1["id"], categories["A"])
    set_tournament_status(client, tournament["id"], "in_progress")

    assert queue_of(client, a2["id"]) == []


# Tabla «Exhibición en la cola»


@pytest.fixture()
def in_progress(client, tournament, find_category, set_tournament_status):
    """Torneo en curso con 3 campeones sin pelea (A, B, C) y una categoría con 4 peleadores (D) en el área 1."""
    a1, a2 = areas_of(client, tournament["id"])
    categories = enroll_field(client, find_category, tournament["id"], {"A": 1, "B": 1, "C": 1, "D": 4})
    assign(client, tournament["id"], a1["id"], categories["D"])
    set_tournament_status(client, tournament["id"], "in_progress")
    return {"a1": a1, "a2": a2, "categories": categories, "champions": champion_ids(client, tournament["id"])}


def test_exhibicion_caso_1_y_4_con_area_va_al_final_de_ella_sin_pases_directos(client, tournament, in_progress):
    a2 = in_progress["a2"]
    assign(client, tournament["id"], a2["id"], in_progress["categories"]["D"])

    bracket = create_exhibition(client, tournament["id"], in_progress["champions"], area_id=a2["id"])

    queue = queue_of(client, a2["id"])
    mine = [m for m in queue if m["bracket_id"] == bracket["id"]]
    assert len(mine) == 2, "3 atletas: un pase directo (fuera de la cola) y dos combates"
    assert [m["queue_position"] for m in queue][-2:] == [len(queue) - 1, len(queue)]
    assert [(m["round_number"], m["slot"]) for m in mine] == sorted((m["round_number"], m["slot"]) for m in mine)
    assert all(m["area_id"] is None for m in bracket["matches"] if m["status"] == "bye")


def test_exhibicion_caso_2_sin_area_va_al_area_de_menor_carga(client, tournament, in_progress):
    bracket = create_exhibition(client, tournament["id"], in_progress["champions"][:2])

    assert [m["bracket_id"] for m in queue_of(client, in_progress["a2"]["id"])] == [bracket["id"]]


def test_exhibicion_caso_2_con_empate_de_carga_va_al_area_de_menor_id(client, tournament, find_category, set_tournament_status):
    a1, a2 = areas_of(client, tournament["id"])
    enroll_field(client, find_category, tournament["id"], {"A": 1, "B": 1})
    set_tournament_status(client, tournament["id"], "in_progress")

    bracket = create_exhibition(client, tournament["id"], champion_ids(client, tournament["id"]))

    assert [m["bracket_id"] for m in queue_of(client, a1["id"])] == [bracket["id"]]
    assert queue_of(client, a2["id"]) == []


def test_exhibicion_caso_3_un_area_inexistente_es_422(client, tournament, in_progress):
    resp = client.post(
        f"/api/v1/tournaments/{tournament['id']}/exhibition-brackets",
        json={"athlete_ids": in_progress["champions"][:2], "area_id": 99999},
    )

    assert resp.status_code == 422
    assert client.get(f"/api/v1/tournaments/{tournament['id']}/exhibition-brackets").json() == []


def test_exhibicion_caso_5_borrar_la_llave_deja_la_cola_contigua(client, tournament, in_progress):
    a1 = in_progress["a1"]
    bracket = create_exhibition(client, tournament["id"], in_progress["champions"][:2], area_id=a1["id"])
    queue = queue_of(client, a1["id"])
    exhibition = next(m for m in queue if m["bracket_id"] == bracket["id"])
    others = [m["id"] for m in queue if m["id"] != exhibition["id"]]
    assert client.put(f"/api/v1/areas/{a1['id']}/queue", json={"match_ids": [exhibition["id"], *others]}).status_code == 200

    assert client.delete(f"/api/v1/exhibition-brackets/{bracket['id']}").status_code == 204

    after = queue_of(client, a1["id"])
    assert [m["id"] for m in after] == others
    assert_contiguous(after)


def test_exhibicion_caso_6_un_combate_de_exhibicion_se_mueve_como_cualquiera(client, tournament, in_progress):
    bracket = create_exhibition(client, tournament["id"], in_progress["champions"][:2], area_id=in_progress["a1"]["id"])
    match = next(m for m in queue_of(client, in_progress["a1"]["id"]) if m["bracket_id"] == bracket["id"])

    resp = client.post(f"/api/v1/matches/{match['id']}/move", json={"area_id": in_progress["a2"]["id"]})

    assert resp.status_code == 200 and resp.json()["area_id"] == in_progress["a2"]["id"]


# Tabla «Mover y reordenar»


@pytest.fixture()
def board(client, tournament, find_category, set_tournament_status):
    """En curso. A1: categoría X de 4 (r1 s0, r1 s1, final) y A2: categoría Y de 2 (un combate)."""
    a1, a2 = areas_of(client, tournament["id"])
    categories = enroll_field(client, find_category, tournament["id"], {"A": 4, "B": 2})
    assign(client, tournament["id"], a1["id"], categories["A"])
    assign(client, tournament["id"], a2["id"], categories["B"])
    set_tournament_status(client, tournament["id"], "in_progress")
    a, m, b = queue_of(client, a1["id"])
    (c,) = queue_of(client, a2["id"])
    return {"tournament_id": tournament["id"], "a1": a1, "a2": a2, "a": a, "m": m, "b": b, "c": c, "categories": categories}


def ids(queue):
    return [m["id"] for m in queue]


def move(client, match, area):
    return client.post(f"/api/v1/matches/{match['id']}/move", json={"area_id": area["id"]})


def test_caso_1_la_cola_trae_todos_los_combates_del_area_por_numero(client, board):
    queue = queue_of(client, board["a1"]["id"])

    assert ids(queue) == [board["a"]["id"], board["m"]["id"], board["b"]["id"]]
    assert_contiguous(queue)


def test_caso_1_la_cola_incluye_los_terminados(client, board, score_rounds):
    score_rounds(client, board["c"]["id"], (5, 0), (5, 0))

    assert [m["status"] for m in queue_of(client, board["a2"]["id"])] == ["finished"]


def test_caso_1_la_cola_es_publica_salvo_en_draft_sin_token(anon_client, client, draft_tournament):
    area = areas_of(client, draft_tournament["id"])[0]

    assert anon_client.get(f"/api/v1/areas/{area['id']}/queue").status_code == 404
    assert client.get(f"/api/v1/areas/{area['id']}/queue").json() == []
    assert client.get("/api/v1/areas/99999/queue").status_code == 404


def test_caso_2_mover_un_pendiente_lo_deja_al_final_del_destino(client, board):
    resp = move(client, board["m"], board["a2"])

    assert resp.status_code == 200 and resp.json()["area_id"] == board["a2"]["id"]
    assert ids(queue_of(client, board["a1"]["id"])) == [board["a"]["id"], board["b"]["id"]]
    in_a2 = queue_of(client, board["a2"]["id"])
    assert ids(in_a2) == [board["c"]["id"], board["m"]["id"]] and in_a2[1]["queue_position"] == 2
    assert_contiguous(queue_of(client, board["a1"]["id"]))


def test_caso_3_mover_a_la_misma_area_lo_pasa_al_final(client, board):
    resp = move(client, board["a"], board["a1"])

    assert resp.status_code == 200
    queue = queue_of(client, board["a1"]["id"])
    assert ids(queue) == [board["m"]["id"], board["b"]["id"], board["a"]["id"]]
    assert_contiguous(queue)


def test_caso_4_no_se_mueve_un_combate_en_combate_ni_terminado(client, board, score_rounds):
    score_rounds(client, board["a"]["id"], (5, 0))
    score_rounds(client, board["c"]["id"], (5, 0), (5, 0))

    assert move(client, board["a"], board["a2"]).status_code == 409
    assert move(client, board["c"], board["a1"]).status_code == 409
    assert ids(queue_of(client, board["a1"]["id"])) == [board["a"]["id"], board["m"]["id"], board["b"]["id"]]


def test_caso_4_un_pase_directo_no_se_mueve(client, tournament, find_category, set_tournament_status, db_session):
    a1, a2 = areas_of(client, tournament["id"])
    enroll_field(client, find_category, tournament["id"], {"A": 3})
    set_tournament_status(client, tournament["id"], "in_progress")
    bye = db_session.scalars(select(Match).where(Match.status == "bye")).one()

    assert bye.area_id is None
    assert client.post(f"/api/v1/matches/{bye.id}/move", json={"area_id": a2["id"]}).status_code == 409


def test_caso_5_un_area_inexistente_o_de_otro_torneo_es_422_y_un_combate_inexistente_404(client, board):
    other = client.post("/api/v1/tournaments", json={"name": "Otra", "date": "2026-11-20", "location": "X"}).json()
    foreign = areas_of(client, other["id"])[0]

    assert client.post(f"/api/v1/matches/{board['a']['id']}/move", json={"area_id": 99999}).status_code == 422
    assert move(client, board["a"], foreign).status_code == 422
    assert client.post("/api/v1/matches/99999/move", json={"area_id": board["a1"]["id"]}).status_code == 404


def test_caso_6_un_combate_llamado_o_listo_conserva_fase_e_inspeccion(client, board, db_session):
    match = db_session.get(Match, board["a"]["id"])
    match.stored_phase, match.red_inspected, match.blue_inspected = MatchPhase.READY, True, True
    db_session.commit()

    resp = move(client, board["a"], board["a2"])

    assert resp.status_code == 200
    assert (resp.json()["phase"], resp.json()["red_inspected"], resp.json()["blue_inspected"]) == ("ready", True, True)


def test_caso_7_los_combates_movidos_llegan_al_final_en_orden_de_llegada(client, board):
    move(client, board["b"], board["a2"])
    move(client, board["a"], board["a2"])

    assert ids(queue_of(client, board["a2"]["id"])) == [board["c"]["id"], board["b"]["id"], board["a"]["id"]]


def test_caso_8_reordenar_deja_fijos_a_los_no_pendientes(client, tournament, find_category, set_tournament_status, score_rounds):
    a1, _ = areas_of(client, tournament["id"])
    categories = enroll_field(client, find_category, tournament["id"], {"A": 2, "B": 4})
    short, long = categories["A"], categories["B"]
    assert short["id"] < long["id"], "la escena supone que A va antes que B en `GET /categories`"
    assign(client, tournament["id"], a1["id"], short, long)
    set_tournament_status(client, tournament["id"], "in_progress")
    finished_one, a, b, c = queue_of(client, a1["id"])
    score_rounds(client, finished_one["id"], (5, 0), (5, 0))

    resp = client.put(f"/api/v1/areas/{a1['id']}/queue", json={"match_ids": [c["id"], a["id"], b["id"]]})

    assert resp.status_code == 200
    assert ids(resp.json()) == [finished_one["id"], c["id"], a["id"], b["id"]]
    assert ids(queue_of(client, a1["id"])) == [finished_one["id"], c["id"], a["id"], b["id"]]
    assert_contiguous(queue_of(client, a1["id"]))


@pytest.mark.parametrize("variant", ["falta_uno", "de_otra_area", "terminado", "en_combate"])
def test_caso_9_match_ids_distinto_de_los_pendientes_es_422_y_no_cambia_nada(client, board, score_rounds, variant):
    a1 = board["a1"]
    a, m, b = board["a"], board["m"], board["b"]
    if variant == "terminado":
        score_rounds(client, a["id"], (5, 0), (5, 0))
        wrong = [a["id"], m["id"], b["id"]]
    elif variant == "en_combate":
        score_rounds(client, a["id"], (5, 0))
        wrong = [a["id"], m["id"], b["id"]]
    elif variant == "de_otra_area":
        wrong = [a["id"], m["id"], b["id"], board["c"]["id"]]
    else:
        wrong = [a["id"], m["id"]]
    before = keys(queue_of(client, a1["id"]))

    resp = client.put(f"/api/v1/areas/{a1['id']}/queue", json={"match_ids": wrong})

    assert resp.status_code == 422
    assert keys(queue_of(client, a1["id"])) == before


def test_caso_10_un_id_repetido_es_422(client, board):
    a, m, b = board["a"], board["m"], board["b"]

    resp = client.put(f"/api/v1/areas/{board['a1']['id']}/queue", json={"match_ids": [a["id"], a["id"], m["id"], b["id"]]})

    assert resp.status_code == 422


def test_mover_y_reordenar_solo_con_el_torneo_en_curso(client, board, tournament, score_rounds):
    score_rounds(client, board["c"]["id"], (5, 0), (5, 0))
    for match in (board["a"], board["m"], board["b"]):
        score_rounds(client, match["id"], (5, 0), (5, 0))
    assert client.post(f"/api/v1/tournaments/{tournament['id']}/finish").status_code == 200

    assert move(client, board["a"], board["a2"]).status_code == 409
    assert client.put(f"/api/v1/areas/{board['a1']['id']}/queue", json={"match_ids": []}).status_code == 409


def test_reordenar_sin_iniciar_es_409(client, draft_tournament):
    area = areas_of(client, draft_tournament["id"])[0]

    assert client.put(f"/api/v1/areas/{area['id']}/queue", json={"match_ids": []}).status_code == 409
