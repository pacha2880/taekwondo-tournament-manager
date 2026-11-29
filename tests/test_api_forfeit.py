"""Retiro: el atleta no se presenta a su combate (`walkover` con `forfeited_athlete_id`) y su deshacer."""

import pytest

from app.models import Match, MatchStatus, Registration, Tournament, TournamentStatus
from app.services.brackets import generate_exhibition_bracket


@pytest.fixture()
def started(client, club, category, register_n_athletes, generate_bracket):
    """Inscribe `n` atletas, inicia el torneo y devuelve las rondas de la llave: `rounds[0]` es la primera."""

    def _start(n):
        register_n_athletes(client, club, category, n)
        matches = generate_bracket(client, category).json()["matches"]
        return [[m for m in matches if m["round_number"] == r] for r in range(1, max(m["round_number"] for m in matches) + 1)]

    return _start


def _forfeit(client, match, athlete_id):
    return client.post(f"/api/v1/matches/{match['id']}/forfeit", json={"athlete_id": athlete_id})


def _undo(client, match):
    return client.delete(f"/api/v1/matches/{match['id']}/forfeit")


def _get(client, match):
    return client.get(f"/api/v1/matches/{match['id']}").json()


def _podium(client, category):
    podiums = client.get(f"/api/v1/tournaments/{category['tournament_id']}/podiums").json()
    podium = next(p for p in podiums if p["category_id"] == category["id"])
    return [podium[medal] and podium[medal]["id"] for medal in ("gold", "silver", "bronze")]


def _without_both_sides(db_session, match):
    """Deja el combate como un `no_contest` (como si sus dos lados hubieran quedado descalificados)."""
    row = db_session.get(Match, match["id"])
    row.status, row.athlete_red_id, row.athlete_blue_id = MatchStatus.NO_CONTEST, None, None
    db_session.commit()


def test_forfeit_gives_a_walkover_to_the_other_athlete_who_advances(client, started):
    [semifinals, [final]] = started(4)
    match = semifinals[0]

    resp = _forfeit(client, match, match["athlete_red_id"])

    assert resp.status_code == 200
    result = resp.json()
    assert (result["status"], result["winner_id"], result["forfeited_athlete_id"]) == (
        "walkover",
        match["athlete_blue_id"],
        match["athlete_red_id"],
    )
    assert result["winner_name"] == result["athlete_blue_name"]
    assert _get(client, final)["athlete_red_id"] == match["athlete_blue_id"]  # slot par: lado rojo


def test_forfeit_of_an_athlete_who_is_not_in_the_match_is_422(client, started):
    [semifinals, _] = started(4)

    resp = _forfeit(client, semifinals[0], semifinals[1]["athlete_red_id"])

    assert resp.status_code == 422
    assert _get(client, semifinals[0])["status"] == "pending"


def test_forfeit_with_rounds_loaded_is_409(client, started, score_rounds):
    [semifinals, _] = started(4)
    score_rounds(client, semifinals[0]["id"], (10, 5))

    resp = _forfeit(client, semifinals[0], semifinals[0]["athlete_red_id"])

    assert resp.status_code == 409
    assert _get(client, semifinals[0])["status"] == "pending"


def test_forfeit_of_a_finished_match_is_409(client, started, score_rounds):
    [semifinals, _] = started(4)
    score_rounds(client, semifinals[0]["id"], (10, 5), (10, 5))

    assert _forfeit(client, semifinals[0], semifinals[0]["athlete_red_id"]).status_code == 409


def test_forfeit_of_a_bye_is_409(client, started):
    [first_round, _] = started(3)
    bye = next(m for m in first_round if m["status"] == "bye")

    assert _forfeit(client, bye, bye["athlete_red_id"] or bye["athlete_blue_id"]).status_code == 409


def test_forfeit_twice_is_409_and_so_is_an_automatic_walkover(client, db_session, started):
    [semifinals, _] = started(4)
    athlete = semifinals[0]["athlete_red_id"]
    assert _forfeit(client, semifinals[0], athlete).status_code == 200
    db_session.get(Match, semifinals[1]["id"]).status = MatchStatus.WALKOVER  # como uno automático, sin retiro
    db_session.commit()

    assert _forfeit(client, semifinals[0], athlete).status_code == 409
    assert _forfeit(client, semifinals[1], semifinals[1]["athlete_red_id"]).status_code == 409


def test_forfeit_of_a_match_without_both_athletes_is_409(client, started):
    [_, [final]] = started(4)

    resp = _forfeit(client, final, 1)

    assert resp.status_code == 409
    assert resp.json()["detail"] == "El combate todavía no tiene ambos atletas definidos"


def test_forfeit_needs_the_tournament_in_progress(client, db_session, started):
    [semifinals, _] = started(4)
    db_session.query(Tournament).update({"stored_status": TournamentStatus.FINISHED})
    db_session.commit()

    assert _forfeit(client, semifinals[0], semifinals[0]["athlete_red_id"]).status_code == 409
    assert _undo(client, semifinals[0]).status_code == 409


def test_forfeit_of_a_missing_match_is_404(client):
    assert client.post("/api/v1/matches/9999/forfeit", json={"athlete_id": 1}).status_code == 404
    assert client.delete("/api/v1/matches/9999/forfeit").status_code == 404


def test_the_winner_of_a_forfeit_facing_a_no_contest_wins_the_next_match_by_walkover(client, db_session, started):
    [semifinals, [final]] = started(4)
    _without_both_sides(db_session, semifinals[1])

    _forfeit(client, semifinals[0], semifinals[0]["athlete_red_id"])

    result = _get(client, final)
    assert (result["status"], result["winner_id"], result["forfeited_athlete_id"]) == (
        "walkover",
        semifinals[0]["athlete_blue_id"],
        None,
    )


def test_undo_forfeit_brings_the_match_back_and_empties_the_next_slot(client, started):
    [semifinals, [final]] = started(4)
    _forfeit(client, semifinals[1], semifinals[1]["athlete_red_id"])
    assert _get(client, final)["athlete_blue_id"] == semifinals[1]["athlete_blue_id"]  # slot impar: lado azul

    resp = _undo(client, semifinals[1])

    assert resp.status_code == 200
    result = resp.json()
    assert (result["status"], result["winner_id"], result["forfeited_athlete_id"]) == ("pending", None, None)
    assert result["athlete_red_name"] is not None
    assert _get(client, final)["athlete_blue_id"] is None


def test_undo_forfeit_of_a_match_without_a_forfeit_is_409(client, started, score_rounds):
    [semifinals, _] = started(4)
    score_rounds(client, semifinals[0]["id"], (10, 5), (10, 5))

    for match in semifinals:  # uno terminado y otro pendiente
        resp = _undo(client, match)
        assert resp.status_code == 409
        assert resp.json()["detail"] == "Este combate no tiene un retiro para deshacer"


def test_undo_forfeit_is_409_if_the_next_match_already_has_rounds(client, started, score_rounds):
    [semifinals, [final]] = started(4)
    _forfeit(client, semifinals[0], semifinals[0]["athlete_red_id"])
    score_rounds(client, semifinals[1]["id"], (10, 5), (10, 5))
    score_rounds(client, final["id"], (10, 5))

    assert _undo(client, semifinals[0]).status_code == 409
    assert _get(client, semifinals[0])["status"] == "walkover"


def test_undo_forfeit_is_409_if_the_next_match_was_resolved(client, db_session, started):
    [semifinals, [final]] = started(4)
    _without_both_sides(db_session, semifinals[1])
    _forfeit(client, semifinals[0], semifinals[0]["athlete_red_id"])

    assert _undo(client, semifinals[0]).status_code == 409
    assert _get(client, final)["status"] == "walkover"


def test_forfeit_works_in_an_exhibition_bracket(client, db_session, tournament, started):
    started(4)
    athlete_ids = [r.athlete_id for r in db_session.query(Registration)]
    bracket = generate_exhibition_bracket(db_session, db_session.get(Tournament, tournament["id"]), athlete_ids, None)
    db_session.commit()
    first = next(m for m in bracket.matches if m.round_number == 1)
    red, blue = first.athlete_red_id, first.athlete_blue_id

    resp = client.post(f"/api/v1/matches/{first.id}/forfeit", json={"athlete_id": red})

    assert resp.status_code == 200
    assert (resp.json()["status"], resp.json()["winner_id"]) == ("walkover", blue)
    assert client.delete(f"/api/v1/matches/{first.id}/forfeit").json()["status"] == "pending"


def test_who_forfeits_the_final_gets_no_medal(client, category, started, score_rounds):
    [semifinals, [final]] = started(4)
    for semifinal in semifinals:
        score_rounds(client, semifinal["id"], (10, 5), (10, 5))  # gana el rojo
    final = _get(client, final)

    _forfeit(client, final, final["athlete_blue_id"])

    # Oro: el rojo de la final; plata: quien perdió con él peleando; bronce: quien perdió la otra semifinal.
    assert _podium(client, category) == [
        final["athlete_red_id"],
        semifinals[0]["athlete_blue_id"],
        semifinals[1]["athlete_blue_id"],
    ]


def test_who_forfeits_a_semifinal_against_the_champion_gets_no_medal(client, category, started, score_rounds):
    [semifinals, [final]] = started(4)
    _forfeit(client, semifinals[0], semifinals[0]["athlete_red_id"])
    score_rounds(client, semifinals[1]["id"], (10, 5), (10, 5))
    score_rounds(client, final["id"], (10, 5), (10, 5))  # gana el rojo: el que avanzó de la primera semifinal

    # Oro: el que ganó sin pelear; plata: quien perdió la final; bronce: quien perdió la otra semifinal.
    assert _podium(client, category) == [
        semifinals[0]["athlete_blue_id"],
        semifinals[1]["athlete_red_id"],
        semifinals[1]["athlete_blue_id"],
    ]


def test_a_champion_whose_only_rival_forfeits_is_without_fight_in_podium_and_ranking(client, category, started):
    [[final]] = started(2)

    _forfeit(client, final, final["athlete_red_id"])

    podiums = client.get(f"/api/v1/tournaments/{category['tournament_id']}/podiums").json()
    podium = next(p for p in podiums if p["category_id"] == category["id"])
    assert (podium["gold"]["id"], podium["silver"], podium["without_fight"]) == (final["athlete_blue_id"], None, True)
    [club] = client.get(f"/api/v1/tournaments/{category['tournament_id']}/ranking").json()
    assert (club["points"], club["gold"], club["silver"], club["without_fight"]) == (1, 0, 0, 1)
