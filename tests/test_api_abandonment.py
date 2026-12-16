"""Lesión, abandono, descalificación de la mesa y motivo de la victoria (0.12.0, docs/BACKLOG.md)."""

from app.models import Match, MatchStatus


def _forfeit(client, match, athlete_id, win_method=None):
    body = {"athlete_id": athlete_id}
    if win_method:
        body["win_method"] = win_method
    return client.post(f"/api/v1/matches/{match['id']}/forfeit", json=body)


def _get(client, match):
    return client.get(f"/api/v1/matches/{match['id']}").json()


def test_casos_1_2_3_y_6_abandono_con_rounds_o_retiro_sin_rounds_y_deshacerlo(
    client, db_session, started_bracket, score_rounds
):
    [[first, second], [final]] = started_bracket(4)
    score_rounds(client, first["id"], (10, 5))

    # Caso 2: sin rounds es walkover por retiro; caso 3: el motivo `withdrawal` se acepta explícito y `points` no.
    assert _forfeit(client, second, second["athlete_red_id"], "points").status_code == 422
    walkover = _forfeit(client, second, second["athlete_red_id"], "withdrawal")
    assert walkover.status_code == 200
    assert (walkover.json()["status"], walkover.json()["win_method"]) == ("walkover", "withdrawal")

    resp = _forfeit(client, first, first["athlete_blue_id"])  # caso 1: con rounds los conserva y gana el rival

    assert resp.status_code == 200
    result = resp.json()
    assert (result["status"], result["winner_id"], result["win_method"], result["forfeited_athlete_id"]) == (
        "finished",
        first["athlete_red_id"],
        "withdrawal",
        first["athlete_blue_id"],
    )
    assert len(result["round_scores"]) == 1
    assert result["finished_at"] is not None
    assert _get(client, final)["athlete_red_id"] == first["athlete_red_id"]
    # Quién cargó el resultado queda en la base.
    db_session.expire_all()
    assert db_session.get(Match, first["id"]).round_scores[0].recorded_by == "admin"
    assert db_session.get(Match, second["id"]).result_recorded_by == "admin"

    # Caso 6 (y motivo 7): deshacerlo vuelve a pendiente con sus rounds y sin motivo.
    undone = client.delete(f"/api/v1/matches/{first['id']}/forfeit")

    assert undone.status_code == 200
    result = undone.json()
    assert (result["status"], result["winner_id"], result["win_method"], result["forfeited_athlete_id"]) == ("pending", None, None, None)
    assert len(result["round_scores"]) == 1
    assert _get(client, final)["athlete_red_id"] is None

    _forfeit(client, first, first["athlete_blue_id"])  # si el siguiente combate ya tiene rounds, no se deshace
    score_rounds(client, final["id"], (10, 5))
    assert client.delete(f"/api/v1/matches/{first['id']}/forfeit").status_code == 409


def test_casos_3_4_7_y_8_descalificacion_de_la_mesa_y_motivo_por_puntos(client, category, started_bracket, score_rounds):
    [[first, second], [final]] = started_bracket(4)
    assert _get(client, first)["win_method"] is None

    # Motivos 1 y 2: un combate en curso no tiene motivo; el round que lo decide da `points`.
    score_rounds(client, first["id"], (10, 5))
    assert _get(client, first)["win_method"] is None
    score_rounds(client, first["id"], (10, 5))  # reenvío del round 1: 409, no cambia nada
    client.post(f"/api/v1/matches/{first['id']}/rounds", json={"round_number": 2, "red_points": 10, "blue_points": 5})
    assert _get(client, first)["win_method"] == "points"

    # Caso 8: el round decisivo terminó el combate; caso 4: terminado, sin los dos atletas o atleta de otro combate.
    assert _forfeit(client, first, first["athlete_blue_id"], "disqualification").status_code == 409
    assert _forfeit(client, first, first["athlete_red_id"]).status_code == 409
    assert _forfeit(client, final, 1).status_code == 409
    assert _forfeit(client, second, first["athlete_red_id"]).status_code == 422

    # Caso 3 sin rounds; caso 7: no toca la inscripción.
    before = client.get("/api/v1/registrations", params={"tournament_id": category["tournament_id"]}).json()
    result = _forfeit(client, second, second["athlete_red_id"], "disqualification").json()
    assert (result["status"], result["win_method"], result["winner_id"]) == (
        "walkover", "disqualification", second["athlete_blue_id"]
    )
    assert client.get("/api/v1/registrations", params={"tournament_id": category["tournament_id"]}).json() == before
    assert _get(client, second)["athlete_red_disqualified"] is False

    # Caso 3 con rounds.
    score_rounds(client, final["id"], (5, 10))
    result = _forfeit(client, final, first["athlete_red_id"], "disqualification").json()
    assert (result["status"], result["win_method"], result["winner_id"]) == (
        "finished", "disqualification", second["athlete_blue_id"]
    )


def test_caso_5_an_abandonment_with_rounds_counts_as_lost_fighting_and_takes_the_bronze(
    client, started_bracket, score_rounds, category
):
    [semifinals, [final]] = started_bracket(4)
    _forfeit(client, semifinals[0], semifinals[0]["athlete_red_id"])  # semifinal del campeón: retiro sin rounds
    score_rounds(client, semifinals[1]["id"], (10, 5))
    _forfeit(client, semifinals[1], semifinals[1]["athlete_red_id"])  # la otra: abandono con 1 round
    final = _get(client, final)
    score_rounds(client, final["id"], (10, 5), (10, 5))

    podiums = client.get(f"/api/v1/tournaments/{category['tournament_id']}/podiums").json()
    podium = next(p for p in podiums if p["category_id"] == category["id"])

    assert podium["gold"]["id"] == semifinals[0]["athlete_blue_id"]
    assert podium["silver"]["id"] == semifinals[1]["athlete_blue_id"]
    assert podium["bronze"]["id"] == semifinals[1]["athlete_red_id"]  # perdió peleando; el del retiro sin rounds no lleva


def test_motivo_5_bye_automatic_walkover_and_no_contest_have_no_method(client, db_session, started_bracket):
    [first_round, [final]] = started_bracket(3)
    bye = next(m for m in first_round if m["status"] == "bye")
    assert _get(client, bye)["win_method"] is None

    row = db_session.get(Match, final["id"])
    row.status = MatchStatus.WALKOVER  # automático: sin forfeited_athlete_id
    db_session.commit()
    assert _get(client, final)["win_method"] is None
