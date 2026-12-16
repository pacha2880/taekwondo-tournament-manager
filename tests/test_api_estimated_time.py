"""Tabla «Hora estimada» de la 0.11.0 (docs/BACKLOG.md): casos 4 a 10 y 13. El número es la fila de la tabla; los casos
1 a 3 (campos del torneo) los cubre `test_api_tournament_schedule.py` y el 11 y el 12 (`finished_at`), los tests de
combates. Torneo con inicio 2027-05-10 13:00 UTC y 10 minutos por combate."""

from tests.schedule_fixtures import *  # noqa: F403 (fixtures)
from tests.schedule_fixtures import at, finish_match, iso, place_in_queue, set_start, starts


def test_casos_4_a_8_la_cola_arranca_a_la_hora_de_inicio_y_parte_del_ultimo_fin_del_area(
    db_session, semifinals, areas, queue, category
):
    first, second, final = semifinals
    place_in_queue(db_session, areas[0].id, first["id"], second["id"], final["id"])

    assert set(starts(queue(areas[0].id)).values()) == {None}  # caso 4: sin hora de inicio

    set_start(db_session, category["tournament_id"])
    assert starts(queue(areas[0].id)) == {first["id"]: iso(13, 0), second["id"]: iso(13, 10), final["id"]: iso(13, 20)}

    finish_match(db_session, first["id"], at(13, 7))  # caso 6: terminó antes, los siguientes se adelantan
    assert starts(queue(areas[0].id)) == {first["id"]: None, second["id"]: iso(13, 7), final["id"]: iso(13, 17)}

    finish_match(db_session, first["id"], at(13, 25))  # caso 7: terminó después, se atrasan
    assert starts(queue(areas[0].id)) == {first["id"]: None, second["id"]: iso(13, 25), final["id"]: iso(13, 35)}

    # Caso 8: el último fin es el más reciente aunque no sea el último de la cola.
    finish_match(db_session, first["id"], at(13, 20))
    finish_match(db_session, second["id"], at(13, 12))
    assert starts(queue(areas[0].id))[final["id"]] == iso(13, 20)


def test_casos_9_y_10_en_combate_cuenta_una_duracion_entera_y_terminado_o_fuera_de_la_cola_no_tiene_hora(
    client, anon_client, db_session, semifinals, areas, queue, category, score_rounds
):
    first, second, _ = semifinals
    place_in_queue(db_session, areas[0].id, first["id"])
    set_start(db_session, category["tournament_id"])

    rows = anon_client.get(
        f"/api/v1/tournaments/{category['tournament_id']}/athletes/{second['athlete_red_id']}/matches"
    ).json()

    assert [(row["id"], row["area_id"], row["estimated_start_at"]) for row in rows] == [(second["id"], None, None)]

    place_in_queue(db_session, areas[0].id, first["id"], second["id"])
    [resp] = score_rounds(client, first["id"], (5, 1))
    assert resp.status_code == 201
    assert starts(queue(areas[0].id)) == {first["id"]: iso(13, 0), second["id"]: iso(13, 10)}

    finish_match(db_session, first["id"], None)  # terminó sin hora de fin: no cuenta para las horas
    assert starts(queue(areas[0].id)) == {first["id"]: None, second["id"]: iso(13, 0)}


def test_casos_8_y_13_cuenta_solo_los_no_terminados_antes_y_cada_area_se_calcula_aparte(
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

    place_in_queue(db_session, areas[0].id, first["id"], second["id"], final["id"])
    finish_match(db_session, second["id"], at(13, 10))  # caso 8: el del medio terminó

    assert starts(queue(areas[0].id)) == {first["id"]: iso(13, 10), second["id"]: None, final["id"]: iso(13, 20)}
