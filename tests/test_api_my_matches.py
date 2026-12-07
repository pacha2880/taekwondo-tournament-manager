"""Tabla «Mis combates» de la 0.11.0 (docs/BACKLOG.md). El número es la fila de la tabla."""

import pytest

from app.models import Athlete, Bracket, Match, MatchStatus
from tests.schedule_fixtures import *  # noqa: F403 (fixtures)
from tests.schedule_fixtures import SENSITIVE_FIELDS, finish_match, iso, keys_of, place_in_queue, set_start


def _athlete_url(tournament_id, athlete_id):
    return f"/api/v1/tournaments/{tournament_id}/athletes/{athlete_id}/matches"


def _club_url(tournament_id, club_id):
    return f"/api/v1/tournaments/{tournament_id}/clubs/{club_id}/matches"


def test_caso_1_el_atleta_ve_su_combate_de_ronda_1_y_el_de_ronda_2_cuando_llega(
    client, anon_client, semifinals, category, score_rounds
):
    first, second, final = semifinals
    url = _athlete_url(category["tournament_id"], first["athlete_red_id"])

    before = anon_client.get(url)
    score_rounds(client, first["id"], (5, 1), (5, 1))  # gana el rojo
    after = anon_client.get(url)

    assert before.status_code == 200
    assert [row["id"] for row in before.json()] == [first["id"]]
    assert sorted(row["id"] for row in after.json()) == sorted([first["id"], final["id"]])


def test_caso_2_trae_area_cola_hora_fase_resultado_y_clubes_sin_datos_sensibles(
    client, anon_client, db_session, semifinals, areas, category, score_rounds
):
    first, second, _ = semifinals
    place_in_queue(db_session, areas[1].id, second["id"], first["id"])
    set_start(db_session, category["tournament_id"])
    score_rounds(client, first["id"], (5, 1), (5, 1))
    red = db_session.get(Athlete, first["athlete_red_id"])

    rows = anon_client.get(_athlete_url(category["tournament_id"], red.id)).json()
    [row] = [r for r in rows if r["id"] == first["id"]]

    assert (row["area_id"], row["area_name"], row["area_color"]) == (areas[1].id, areas[1].name, areas[1].color)
    assert row["queue_position"] == 2
    assert row["estimated_start_at"] is None  # ya terminó
    assert (row["status"], row["phase"]) == ("finished", None)
    assert [(r["round_number"], r["round_winner_id"]) for r in row["round_scores"]] == [(1, red.id), (2, red.id)]
    assert (row["winner_id"], row["winner_name"]) == (red.id, red.name)
    assert row["athlete_red_name"] == red.name
    assert row["athlete_red_club_name"] == row["athlete_blue_club_name"] == "Dojang Central"
    assert row["bracket_name"] == category["name"]
    assert not SENSITIVE_FIELDS & set(keys_of(row))


def test_caso_2_un_pendiente_trae_su_hora_estimada_y_su_fase(anon_client, db_session, semifinals, areas, category):
    first, _, _ = semifinals
    place_in_queue(db_session, areas[0].id, first["id"])
    set_start(db_session, category["tournament_id"])

    [row] = anon_client.get(_athlete_url(category["tournament_id"], first["athlete_blue_id"])).json()

    assert (row["estimated_start_at"], row["phase"], row["status"]) == (iso(13, 0), "pending", "pending")


def test_caso_3_ordena_por_area_y_numero_en_la_cola(anon_client, db_session, semifinals, areas, category, club):
    first, second, final = semifinals  # la final no tiene lados definidos: no sale
    place_in_queue(db_session, areas[0].id, second["id"], final["id"])
    place_in_queue(db_session, areas[1].id, first["id"])

    rows = anon_client.get(_club_url(category["tournament_id"], club["id"])).json()

    assert [row["id"] for row in rows] == [second["id"], first["id"]]


def test_caso_4_los_pases_directos_no_aparecen_y_los_walkover_si(
    client, anon_client, db_session, club, category, register_n_athletes, generate_bracket
):
    register_n_athletes(client, club, category, 3)
    matches = generate_bracket(client, category).json()["matches"]
    [bye] = [m for m in matches if m["status"] == "bye"]
    [real] = [m for m in matches if m["round_number"] == 1 and m["status"] == "pending"]
    finish_match(db_session, real["id"], None, status=MatchStatus.WALKOVER)

    rows = anon_client.get(_club_url(category["tournament_id"], club["id"])).json()

    assert bye["id"] not in {row["id"] for row in rows}
    assert {row["id"]: row["status"] for row in rows}[real["id"]] == "walkover"


def test_caso_5_los_combates_de_exhibicion_del_atleta_aparecen(anon_client, db_session, semifinals, category, club):
    first, _, _ = semifinals
    bracket = Bracket(tournament_id=category["tournament_id"], name="Exhibición 1", size=2)
    db_session.add(bracket)
    db_session.flush()
    match = Match(bracket_id=bracket.id, round_number=1, slot=0, athlete_red_id=first["athlete_red_id"], athlete_blue_id=first["athlete_blue_id"])
    db_session.add(match)
    db_session.commit()

    rows = anon_client.get(_athlete_url(category["tournament_id"], first["athlete_red_id"])).json()

    [shown] = [row for row in rows if row["id"] == match.id]
    assert (shown["bracket_name"], shown["category_id"], shown["rounds_to_win"]) == ("Exhibición 1", None, 2)


def test_caso_6_un_club_con_dos_atletas_en_el_mismo_combate_lo_ve_una_vez(anon_client, semifinals, category, club):
    first, second, _ = semifinals

    ids = [row["id"] for row in anon_client.get(_club_url(category["tournament_id"], club["id"])).json()]

    assert sorted(ids) == sorted([first["id"], second["id"]])


def test_caso_7_antes_de_iniciar_la_lista_esta_vacia(client, anon_client, tournament, athlete, club):
    assert anon_client.get(_athlete_url(tournament["id"], athlete["id"])).json() == []
    assert anon_client.get(_club_url(tournament["id"], club["id"])).json() == []


@pytest.mark.parametrize("by", ["athlete", "club"])
def test_caso_8_un_torneo_en_preparacion_sin_token_es_404_y_con_token_200(
    client, anon_client, draft_tournament, athlete, club, by
):
    url = (_athlete_url if by == "athlete" else _club_url)(draft_tournament["id"], (athlete if by == "athlete" else club)["id"])

    assert anon_client.get(url).status_code == 404
    assert client.get(url).status_code == 200


def test_caso_8_torneo_atleta_o_club_inexistente_es_404(anon_client, tournament, athlete, club):
    assert anon_client.get(_athlete_url(99999, athlete["id"])).status_code == 404
    assert anon_client.get(_athlete_url(tournament["id"], 99999)).status_code == 404
    assert anon_client.get(_club_url(99999, club["id"])).status_code == 404
    assert anon_client.get(_club_url(tournament["id"], 99999)).status_code == 404
