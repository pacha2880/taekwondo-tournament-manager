"""Tabla «Hora estimada» de la 0.11.0 (docs/BACKLOG.md): casos 4 a 10 y 13. El número es la fila de la tabla; los casos
1 a 3 (campos del torneo) los cubre `test_api_tournament_schedule.py` y el 11 y el 12 (`finished_at`), los tests de
combates. Torneo con inicio 2027-05-10 13:00 UTC y 10 minutos por combate."""

from tests.schedule_fixtures import *  # noqa: F403 (fixtures)
from tests.schedule_fixtures import at, finish_match, iso, place_in_queue, set_start, starts


def test_caso_4_sin_hora_de_inicio_ningun_combate_tiene_hora_estimada(db_session, semifinals, areas, queue):
    first, second, final = semifinals
    place_in_queue(db_session, areas[0].id, first["id"], second["id"], final["id"])

    assert set(starts(queue(areas[0].id)).values()) == {None}


def test_caso_5_la_cola_pendiente_arranca_a_la_hora_de_inicio_y_suma_la_duracion(db_session, semifinals, areas, queue, category):
    first, second, final = semifinals
    place_in_queue(db_session, areas[0].id, first["id"], second["id"], final["id"])
    set_start(db_session, category["tournament_id"])

    assert starts(queue(areas[0].id)) == {first["id"]: iso(13, 0), second["id"]: iso(13, 10), final["id"]: iso(13, 20)}


def test_caso_6_si_un_combate_termino_antes_los_siguientes_se_adelantan(db_session, semifinals, areas, queue, category):
    first, second, final = semifinals
    place_in_queue(db_session, areas[0].id, first["id"], second["id"], final["id"])
    set_start(db_session, category["tournament_id"])
    finish_match(db_session, first["id"], at(13, 7))

    assert starts(queue(areas[0].id)) == {first["id"]: None, second["id"]: iso(13, 7), final["id"]: iso(13, 17)}


def test_caso_7_si_un_combate_termino_despues_los_siguientes_se_atrasan(db_session, semifinals, areas, queue, category):
    first, second, final = semifinals
    place_in_queue(db_session, areas[0].id, first["id"], second["id"], final["id"])
    set_start(db_session, category["tournament_id"])
    finish_match(db_session, first["id"], at(13, 25))

    assert starts(queue(areas[0].id)) == {first["id"]: None, second["id"]: iso(13, 25), final["id"]: iso(13, 35)}


def test_caso_8_parte_del_ultimo_fin_del_area_y_cuenta_solo_los_no_terminados_antes(
    db_session, semifinals, areas, queue, category
):
    a, b, c = semifinals
    place_in_queue(db_session, areas[0].id, a["id"], b["id"], c["id"])
    set_start(db_session, category["tournament_id"])
    finish_match(db_session, b["id"], at(13, 10))

    assert starts(queue(areas[0].id)) == {a["id"]: iso(13, 10), b["id"]: None, c["id"]: iso(13, 20)}


def test_caso_8_el_ultimo_fin_es_el_mas_reciente_aunque_no_sea_el_ultimo_de_la_cola(
    db_session, semifinals, areas, queue, category
):
    first, second, final = semifinals
    place_in_queue(db_session, areas[0].id, first["id"], second["id"], final["id"])
    set_start(db_session, category["tournament_id"])
    finish_match(db_session, first["id"], at(13, 20))
    finish_match(db_session, second["id"], at(13, 12))

    assert starts(queue(areas[0].id))[final["id"]] == iso(13, 20)


def test_caso_9_el_combate_en_combate_cuenta_una_duracion_entera(
    client, db_session, semifinals, areas, queue, category, score_rounds
):
    first, second, _ = semifinals
    place_in_queue(db_session, areas[0].id, first["id"], second["id"])
    set_start(db_session, category["tournament_id"])
    [resp] = score_rounds(client, first["id"], (5, 1))
    assert resp.status_code == 201

    assert starts(queue(areas[0].id)) == {first["id"]: iso(13, 0), second["id"]: iso(13, 10)}


def test_caso_10_un_terminado_no_tiene_hora_estimada(db_session, semifinals, areas, queue, category):
    first, second, _ = semifinals
    place_in_queue(db_session, areas[0].id, first["id"], second["id"])
    set_start(db_session, category["tournament_id"])
    finish_match(db_session, first["id"], None)  # terminó sin hora de fin: no cuenta para las horas

    assert starts(queue(areas[0].id)) == {first["id"]: None, second["id"]: iso(13, 0)}


def test_caso_10_un_combate_fuera_de_la_cola_no_tiene_hora_estimada(
    client, anon_client, db_session, semifinals, areas, category
):
    first, second, _ = semifinals
    place_in_queue(db_session, areas[0].id, first["id"])
    set_start(db_session, category["tournament_id"])
    athlete_id = second["athlete_red_id"]

    rows = anon_client.get(f"/api/v1/tournaments/{category['tournament_id']}/athletes/{athlete_id}/matches").json()

    assert [(row["id"], row["area_id"], row["estimated_start_at"]) for row in rows] == [(second["id"], None, None)]


def test_caso_13_reordenar_o_mover_recalcula_las_horas_y_cada_area_se_calcula_aparte(
    db_session, semifinals, areas, queue, category
):
    first, second, final = semifinals
    place_in_queue(db_session, areas[0].id, first["id"], second["id"])
    place_in_queue(db_session, areas[1].id, final["id"])
    set_start(db_session, category["tournament_id"])
    assert starts(queue(areas[0].id)) == {first["id"]: iso(13, 0), second["id"]: iso(13, 10)}
    assert starts(queue(areas[1].id)) == {final["id"]: iso(13, 0)}

    place_in_queue(db_session, areas[0].id, second["id"])  # first se movió al final de la otra área
    place_in_queue(db_session, areas[1].id, final["id"], first["id"])

    assert starts(queue(areas[0].id)) == {second["id"]: iso(13, 0)}
    assert starts(queue(areas[1].id)) == {final["id"]: iso(13, 0), first["id"]: iso(13, 10)}
