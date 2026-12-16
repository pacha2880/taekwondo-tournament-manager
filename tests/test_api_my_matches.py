"""Tabla «Mis combates» de la 0.11.0 (docs/BACKLOG.md). El número es la fila de la tabla."""

from app.models import Athlete, Bracket, Match, MatchStatus
from tests.schedule_fixtures import *  # noqa: F403 (fixtures)
from tests.schedule_fixtures import SENSITIVE_FIELDS, finish_match, iso, keys_of, place_in_queue, set_start


def _athlete_url(tournament_id, athlete_id):
    return f"/api/v1/tournaments/{tournament_id}/athletes/{athlete_id}/matches"


def _club_url(tournament_id, club_id):
    return f"/api/v1/tournaments/{tournament_id}/clubs/{club_id}/matches"


def test_casos_1_a_6_el_atleta_y_el_club_ven_sus_combates_con_area_cola_hora_fase_y_resultado(
    client, anon_client, db_session, semifinals, areas, category, club, score_rounds
):
    first, second, final = semifinals
    tournament_id = category["tournament_id"]
    red = db_session.get(Athlete, first["athlete_red_id"])

    # Casos 3 y 6: por área y número en la cola; un combate con dos atletas del club sale una vez; la final, sin lados
    # definidos, no sale.
    place_in_queue(db_session, areas[0].id, second["id"], final["id"])
    place_in_queue(db_session, areas[1].id, first["id"])
    assert [row["id"] for row in anon_client.get(_club_url(tournament_id, club["id"])).json()] == [second["id"], first["id"]]
    # Caso 1: el atleta ve su combate de ronda 1 (y el de ronda 2 cuando llega, abajo).
    before = anon_client.get(_athlete_url(tournament_id, red.id))
    assert (before.status_code, [row["id"] for row in before.json()]) == (200, [first["id"]])

    # Caso 2: un pendiente trae su hora estimada y su fase.
    place_in_queue(db_session, areas[0].id, first["id"])
    set_start(db_session, tournament_id)
    [pending] = anon_client.get(_athlete_url(tournament_id, first["athlete_blue_id"])).json()
    assert (pending["estimated_start_at"], pending["phase"], pending["status"]) == (iso(13, 0), "pending", "pending")

    # Caso 2: uno terminado trae área, cola, fase, resultado y clubes, sin datos sensibles.
    place_in_queue(db_session, areas[1].id, second["id"], first["id"])
    score_rounds(client, first["id"], (5, 1), (5, 1))  # gana el rojo
    rows = anon_client.get(_athlete_url(tournament_id, red.id)).json()
    assert sorted(row["id"] for row in rows) == sorted([first["id"], final["id"]])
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

    # Caso 5: los combates de exhibición del atleta aparecen.
    bracket = Bracket(tournament_id=tournament_id, name="Exhibición 1", size=2)
    db_session.add(bracket)
    db_session.flush()
    exhibition = Match(bracket_id=bracket.id, round_number=1, slot=0, athlete_red_id=red.id, athlete_blue_id=first["athlete_blue_id"])
    db_session.add(exhibition)
    db_session.commit()
    [shown] = [row for row in anon_client.get(_athlete_url(tournament_id, red.id)).json() if row["id"] == exhibition.id]
    assert (shown["bracket_name"], shown["category_id"], shown["rounds_to_win"]) == ("Exhibición 1", None, 2)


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


def test_casos_7_8_en_preparacion_sin_token_es_404_antes_de_iniciar_la_lista_esta_vacia_e_inexistentes_404(
    client, anon_client, draft_tournament, athlete, club, set_tournament_status
):
    tournament_id = draft_tournament["id"]
    urls = [_athlete_url(tournament_id, athlete["id"]), _club_url(tournament_id, club["id"])]

    for url in urls:
        assert (anon_client.get(url).status_code, client.get(url).status_code) == (404, 200), url
    set_tournament_status(client, tournament_id, "registration_open")
    for url in urls:
        assert anon_client.get(url).json() == [], url
    for url in (_athlete_url(99999, athlete["id"]), _athlete_url(tournament_id, 99999), _club_url(99999, club["id"]), _club_url(tournament_id, 99999)):
        assert anon_client.get(url).status_code == 404, url
