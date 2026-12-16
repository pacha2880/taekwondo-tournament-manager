from tests.schedule_fixtures import *  # noqa: F403
from tests.schedule_fixtures import at, finish_match, iso, place_in_queue, set_start, starts


def test_casos_4_a_8_la_cola_arranca_a_la_hora_de_inicio_y_parte_del_ultimo_fin_del_area(
    db_session, semifinals, areas, queue, category
):
    first, second, final = semifinals
    place_in_queue(db_session, areas[0].id, first["id"], second["id"], final["id"])

    without_start_time = set(starts(queue(areas[0].id)).values())
    assert without_start_time == {None}

    set_start(db_session, category["tournament_id"])
    assert starts(queue(areas[0].id)) == {first["id"]: iso(13, 0), second["id"]: iso(13, 10), final["id"]: iso(13, 20)}

    finish_match(db_session, first["id"], at(13, 7))
    assert starts(queue(areas[0].id)) == {first["id"]: None, second["id"]: iso(13, 7), final["id"]: iso(13, 17)}

    finish_match(db_session, first["id"], at(13, 25))
    assert starts(queue(areas[0].id)) == {first["id"]: None, second["id"]: iso(13, 25), final["id"]: iso(13, 35)}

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

    finish_match(db_session, first["id"], finished_at=None)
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

    place_in_queue(db_session, areas[0].id, second["id"])
    place_in_queue(db_session, areas[1].id, final["id"], first["id"])

    assert starts(queue(areas[0].id)) == {second["id"]: iso(13, 0)}
    assert starts(queue(areas[1].id)) == {final["id"]: iso(13, 0), first["id"]: iso(13, 10)}

    place_in_queue(db_session, areas[0].id, first["id"], second["id"], final["id"])
    finish_match(db_session, second["id"], at(13, 10))

    assert starts(queue(areas[0].id)) == {first["id"]: iso(13, 10), second["id"]: None, final["id"]: iso(13, 20)}
