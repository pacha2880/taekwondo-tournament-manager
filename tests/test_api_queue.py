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


def test_casos_1_3_y_8_la_categoria_con_area_pelea_entera_en_ella_desde_el_sorteo_y_la_otra_area_queda_vacia(
    client, tournament, find_category, set_tournament_status
):
    a1, a2 = areas_of(client, tournament["id"])
    categories = enroll_field(client, find_category, tournament["id"], {"A": 4})
    assign(client, tournament["id"], a2["id"], categories["A"])
    set_tournament_status(client, tournament["id"], "in_progress")

    in_a2 = queue_of(client, a2["id"])

    assert [m["category_id"] for m in in_a2] == [categories["A"]["id"]] * 3
    final = find_match(in_a2, categories["A"], 2)  # caso 3: la final entra sin atletas
    assert final["athlete_red_id"] is None and final["athlete_blue_id"] is None
    assert queue_of(client, a1["id"]) == []


def test_caso_2_pases_directos_y_combates_que_nacen_terminados_no_entran_ni_se_mueven(
    client, tournament, find_category, set_tournament_status, db_session
):
    a1, a2 = areas_of(client, tournament["id"])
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
    # «Mover y reordenar», caso 4: un pase directo no se mueve.
    bye = next(m for m in matches if m.status.value == "bye")
    assert client.post(f"/api/v1/matches/{bye.id}/move", json={"area_id": a2["id"]}).status_code == 409


def test_casos_4_y_5_las_categorias_sin_area_se_reparten_equilibrando_la_carga_y_las_sin_llave_no_suman(
    client, tournament, find_category, set_tournament_status
):
    a1, a2 = areas_of(client, tournament["id"])
    categories = enroll_field(client, find_category, tournament["id"], {"A": 4, "B": 8, "C": 4, "D": 2, "E": 1})
    x, z, w, v, lone = (categories[letter] for letter in "ABCDE")
    festival = next(
        c for c in client.get("/api/v1/categories", params={"tournament_id": tournament["id"]}).json() if c["is_festival"]
    )
    assign(client, tournament["id"], a1["id"], x)

    set_tournament_status(client, tournament["id"], "in_progress")

    assigned = category_areas(client, tournament["id"])
    assert (assigned[x["id"]], assigned[z["id"]], assigned[w["id"]], assigned[v["id"]]) == (
        a1["id"], a2["id"], a1["id"], a1["id"]
    )
    assert assigned[lone["id"]] is None and assigned[festival["id"]] is None


def test_casos_6_y_7_la_cola_va_por_fase_de_la_llave_numerada_de_1_a_n_y_sin_fase_avanzada(
    client, tournament, find_category, set_tournament_status
):
    a1, a2 = areas_of(client, tournament["id"])
    categories = enroll_field(client, find_category, tournament["id"], {"A": 4, "B": 5, "C": 8})
    x, y = sorted((categories["A"], categories["B"]), key=lambda c: c["id"])
    assign(client, tournament["id"], a1["id"], x, y)

    set_tournament_status(client, tournament["id"], "in_progress")

    queue = queue_of(client, a1["id"])
    by_phase = [(m["category_id"], m["round_number"]) for m in queue]
    assert by_phase == [(x["id"], 1), (x["id"], 1), (y["id"], 1), (x["id"], 2), (y["id"], 2), (y["id"], 2), (y["id"], 3)]
    assert [m["slot"] for m in queue if m["category_id"] == x["id"] and m["round_number"] == 1] == [0, 1]
    assert [m["slot"] for m in queue if m["category_id"] == y["id"] and m["round_number"] == 2] == [0, 1]
    in_a2 = queue_of(client, a2["id"])
    assert [m["category_id"] for m in in_a2] == [categories["C"]["id"]] * 7  # C, sin área, va a la de menor carga
    for area_queue in (queue, in_a2):
        assert_contiguous(area_queue)
        assert {(m["phase"], m["red_inspected"], m["blue_inspected"]) for m in area_queue} <= {("pending", False, False)}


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


def test_exhibicion_casos_2_3_5_y_6_area_inexistente_menor_carga_se_mueve_y_al_borrarla_la_cola_queda_contigua(
    client, tournament, in_progress
):
    a1, a2 = in_progress["a1"], in_progress["a2"]
    nowhere = client.post(
        f"/api/v1/tournaments/{tournament['id']}/exhibition-brackets",
        json={"athlete_ids": in_progress["champions"][:2], "area_id": 99999},
    )
    assert nowhere.status_code == 422  # caso 3
    assert client.get(f"/api/v1/tournaments/{tournament['id']}/exhibition-brackets").json() == []

    bracket = create_exhibition(client, tournament["id"], in_progress["champions"][:2])
    assert [m["bracket_id"] for m in queue_of(client, a2["id"])] == [bracket["id"]]  # caso 2: el área de menor carga

    exhibition = queue_of(client, a2["id"])[0]
    moved = client.post(f"/api/v1/matches/{exhibition['id']}/move", json={"area_id": a1["id"]})  # caso 6
    assert moved.status_code == 200 and moved.json()["area_id"] == a1["id"]

    others = [m["id"] for m in queue_of(client, a1["id"]) if m["id"] != exhibition["id"]]
    assert client.put(f"/api/v1/areas/{a1['id']}/queue", json={"match_ids": [exhibition["id"], *others]}).status_code == 200

    assert client.delete(f"/api/v1/exhibition-brackets/{bracket['id']}").status_code == 204  # caso 5

    after = queue_of(client, a1["id"])
    assert [m["id"] for m in after] == others
    assert_contiguous(after)


def test_exhibicion_caso_2_con_empate_de_carga_va_al_area_de_menor_id(client, tournament, find_category, set_tournament_status):
    a1, a2 = areas_of(client, tournament["id"])
    enroll_field(client, find_category, tournament["id"], {"A": 1, "B": 1})
    set_tournament_status(client, tournament["id"], "in_progress")

    bracket = create_exhibition(client, tournament["id"], champion_ids(client, tournament["id"]))

    assert [m["bracket_id"] for m in queue_of(client, a1["id"])] == [bracket["id"]]
    assert queue_of(client, a2["id"]) == []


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


def test_casos_1_2_3_y_7_un_pendiente_movido_va_al_final_del_destino_en_orden_de_llegada(client, board):
    a1, a2, a, m, b, c = (board[key] for key in ("a1", "a2", "a", "m", "b", "c"))
    queue = queue_of(client, a1["id"])
    assert ids(queue) == [a["id"], m["id"], b["id"]]  # caso 1: todos los combates del área, por número
    assert_contiguous(queue)

    resp = move(client, m, a2)  # caso 2

    assert resp.status_code == 200 and resp.json()["area_id"] == a2["id"]
    assert ids(queue_of(client, a1["id"])) == [a["id"], b["id"]]
    in_a2 = queue_of(client, a2["id"])
    assert ids(in_a2) == [c["id"], m["id"]] and in_a2[1]["queue_position"] == 2
    assert_contiguous(queue_of(client, a1["id"]))

    assert move(client, a, a1).status_code == 200  # caso 3: a la misma área lo pasa al final
    queue = queue_of(client, a1["id"])
    assert ids(queue) == [b["id"], a["id"]]
    assert_contiguous(queue)

    move(client, b, a2)  # caso 7
    move(client, a, a2)
    assert ids(queue_of(client, a2["id"])) == [c["id"], m["id"], b["id"], a["id"]]


def test_casos_1_4_5_y_6_no_se_mueve_un_combate_en_combate_ni_terminado_ni_a_otro_torneo_y_se_conserva_la_fase(
    client, board, score_rounds, db_session
):
    a1, a2, a, m, b, c = (board[key] for key in ("a1", "a2", "a", "m", "b", "c"))
    other = client.post("/api/v1/tournaments", json={"name": "Otra", "date": "2026-11-20", "location": "X"}).json()
    foreign = areas_of(client, other["id"])[0]

    # Caso 5: área inexistente o de otro torneo es 422; un combate inexistente, 404.
    assert client.post(f"/api/v1/matches/{a['id']}/move", json={"area_id": 99999}).status_code == 422
    assert move(client, a, foreign).status_code == 422
    assert client.post("/api/v1/matches/99999/move", json={"area_id": a1["id"]}).status_code == 404

    # Caso 6: un combate llamado o listo conserva fase e inspección.
    match = db_session.get(Match, m["id"])
    match.stored_phase, match.red_inspected, match.blue_inspected = MatchPhase.READY, True, True
    db_session.commit()
    resp = move(client, m, a2)
    assert resp.status_code == 200
    assert (resp.json()["phase"], resp.json()["red_inspected"], resp.json()["blue_inspected"]) == ("ready", True, True)

    # Caso 4: en combate o terminado no se mueve; caso 1: la cola incluye los terminados.
    score_rounds(client, a["id"], (5, 0))
    score_rounds(client, c["id"], (5, 0), (5, 0))
    assert move(client, a, a2).status_code == 409
    assert move(client, c, a1).status_code == 409
    assert ids(queue_of(client, a1["id"])) == [a["id"], b["id"]]
    assert [(m["id"], m["status"]) for m in queue_of(client, a2["id"])] == [(c["id"], "finished"), (m["id"], "pending")]


def test_caso_1_la_cola_es_publica_salvo_en_draft_y_reordenar_sin_iniciar_es_409(anon_client, client, draft_tournament):
    area = areas_of(client, draft_tournament["id"])[0]

    assert anon_client.get(f"/api/v1/areas/{area['id']}/queue").status_code == 404
    assert client.get(f"/api/v1/areas/{area['id']}/queue").json() == []
    assert client.get("/api/v1/areas/99999/queue").status_code == 404
    assert client.put(f"/api/v1/areas/{area['id']}/queue", json={"match_ids": []}).status_code == 409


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


def test_casos_9_y_10_match_ids_distinto_de_los_pendientes_es_422_y_con_el_torneo_terminado_409(
    client, board, tournament, score_rounds
):
    a1, a2, a, m, b, c = (board[key] for key in ("a1", "a2", "a", "m", "b", "c"))
    url = f"/api/v1/areas/{a1['id']}/queue"
    before = keys(queue_of(client, a1["id"]))

    def rejected(match_ids):
        resp = client.put(url, json={"match_ids": match_ids})
        assert resp.status_code == 422, match_ids
        assert keys(queue_of(client, a1["id"])) == before

    rejected([a["id"], m["id"]])  # falta uno
    rejected([a["id"], m["id"], b["id"], c["id"]])  # uno de otra área
    rejected([a["id"], a["id"], m["id"], b["id"]])  # caso 10: un id repetido
    score_rounds(client, a["id"], (5, 0), (5, 0))
    rejected([a["id"], m["id"], b["id"]])  # uno terminado
    score_rounds(client, m["id"], (5, 0))
    rejected([m["id"], b["id"]])  # uno en combate

    # Mover y reordenar solo con el torneo en curso.
    client.post(f"/api/v1/matches/{m['id']}/rounds", json={"round_number": 2, "red_points": 5, "blue_points": 0})
    for match in (b, c):
        score_rounds(client, match["id"], (5, 0), (5, 0))
    assert client.post(f"/api/v1/tournaments/{tournament['id']}/finish").status_code == 200

    assert move(client, a, a2).status_code == 409
    assert client.put(url, json={"match_ids": []}).status_code == 409
