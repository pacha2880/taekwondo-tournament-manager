"""Descalificados en la llave: ganan sin pelear los que los enfrentan, y los combates sin ganador suben en cascada."""

import pytest

from app.models import Match, MatchStatus, Registration, WeighInStatus


@pytest.fixture()
def bracket_with(client, club, category, tournament, register_n_athletes, set_tournament_status, generate_bracket, db_session):
    """Inscribe `n` atletas, descalifica a los de los índices dados y sortea la llave (los demás se pesan al iniciar).
    `disqualified` es una lista de índices o un {índice: estado del pesaje}."""

    def _build(n, disqualified):
        registrations = register_n_athletes(client, club, category, n)
        set_tournament_status(client, tournament["id"], "weigh_in")
        if not isinstance(disqualified, dict):
            disqualified = dict.fromkeys(disqualified, WeighInStatus.DISQUALIFIED)
        for index, status in disqualified.items():
            db_session.get(Registration, registrations[index]["id"]).weigh_in_status = status
        db_session.commit()
        resp = generate_bracket(client, category)
        assert resp.status_code == 200
        return [r["athlete_id"] for r in registrations], resp.json()["matches"]

    return _build


def _by_status(matches, status):
    return [m for m in matches if m["status"] == status]


def test_a_disqualified_athlete_loses_by_walkover_the_winner_advances_and_the_bracket_flags_the_athlete(
    client, anon_client, bracket_with, category
):
    athlete_ids, matches = bracket_with(4, [0])

    [walkover] = _by_status(matches, "walkover")
    assert walkover["round_number"] == 1
    assert walkover["winner_id"] in athlete_ids[1:]
    assert {walkover["athlete_red_disqualified"], walkover["athlete_blue_disqualified"]} == {True, False}
    final = next(m for m in matches if m["id"] == walkover["next_match_id"])
    assert walkover["winner_id"] in (final["athlete_red_id"], final["athlete_blue_id"])

    public = anon_client.get(f"/api/v1/categories/{category['id']}/bracket").json()["matches"]
    flagged = {
        side_id
        for m in public
        for side_id, flag in ((m["athlete_red_id"], m["athlete_red_disqualified"]), (m["athlete_blue_id"], m["athlete_blue_disqualified"]))
        if flag
    }
    assert flagged == {athlete_ids[0]}
    match = next(m for m in public if m["athlete_red_disqualified"] or m["athlete_blue_disqualified"])
    assert client.get(f"/api/v1/matches/{match['id']}").json()["athlete_red_disqualified"] == match["athlete_red_disqualified"]


def test_disqualified_or_no_show_athletes_never_reach_round_two(bracket_with):
    no_show = {0: WeighInStatus.NO_SHOW}  # no presentarse al pesaje cuenta como descalificado
    athlete_ids, matches = bracket_with(8, {**no_show, **dict.fromkeys([1, 2, 3], WeighInStatus.DISQUALIFIED)})

    assert len(_by_status(matches, "walkover")) == 4
    round_two = {a for m in matches if m["round_number"] == 2 for a in (m["athlete_red_id"], m["athlete_blue_id"])}
    assert round_two == set(athlete_ids[4:])


def test_two_disqualified_athletes_facing_each_other_have_no_contest_and_rounds_are_rejected(
    bracket_with, client, score_rounds
):
    # 4 inscritos, 3 descalificados: un habilitado contra uno, los otros dos entre sí.
    athlete_ids, matches = bracket_with(4, [1, 2, 3])

    [no_contest] = _by_status(matches, "no_contest")
    assert no_contest["winner_id"] is None
    assert no_contest["athlete_red_disqualified"] and no_contest["athlete_blue_disqualified"]
    [final] = [m for m in matches if m["round_number"] == 2]
    assert final["status"] == "walkover"
    assert final["winner_id"] == athlete_ids[0]
    for status in ("walkover", "no_contest"):
        match = _by_status(matches, status)[0]
        resp = score_rounds(client, match["id"], (10, 5))[0]
        assert resp.status_code == 409, status


def test_one_enabled_with_two_disqualified_wins_the_final_and_finish_counts_them_as_played(
    client, bracket_with, tournament
):
    athlete_ids, matches = bracket_with(3, [1, 2])

    assert sorted(m["status"] for m in matches) == ["bye", "no_contest", "walkover"]
    [final] = [m for m in matches if m["round_number"] == 2]
    assert final["winner_id"] == athlete_ids[0]
    assert client.post(f"/api/v1/tournaments/{tournament['id']}/finish").status_code == 200


def test_when_everyone_is_disqualified_there_is_no_winner(bracket_with):
    _, matches = bracket_with(4, [0, 1, 2, 3])

    assert {m["status"] for m in matches} == {"no_contest"}
    assert all(m["winner_id"] is None for m in matches)
    final = [m for m in matches if m["next_match_id"] is None][0]
    assert final["athlete_red_id"] is None and final["athlete_blue_id"] is None


def test_a_real_winner_facing_a_no_contest_advances_by_walkover(client, bracket_with, score_rounds, db_session):
    athlete_ids, matches = bracket_with(4, [])
    first, second = sorted((m for m in matches if m["round_number"] == 1), key=lambda m: m["slot"])
    db_session.get(Match, first["id"]).status = MatchStatus.NO_CONTEST
    db_session.commit()

    score_rounds(client, second["id"], (10, 5), (10, 5))

    final = client.get(f"/api/v1/matches/{first['next_match_id']}").json()
    assert final["status"] == "walkover"
    assert final["winner_id"] == second["athlete_red_id"]


def test_one_enabled_athlete_wins_even_when_disqualified_ones_get_byes_and_byes_and_cascades_answer_409(
    client, bracket_with, score_rounds
):
    # 5 inscritos con 4 descalificados: bye al habilitado y walkover en cascada con un lado vacío.
    athlete_ids, matches = bracket_with(5, [1, 2, 3, 4])

    assert sorted(m["status"] for m in matches if m["round_number"] == 1) == ["bye", "no_contest", "no_contest", "no_contest"]
    [final] = [m for m in matches if m["next_match_id"] is None]
    assert (final["status"], final["winner_id"]) == ("walkover", athlete_ids[0])
    [bye] = _by_status(matches, "bye")
    cascade = next(m for m in _by_status(matches, "walkover") if m["round_number"] > 1)
    assert None in (cascade["athlete_red_id"], cascade["athlete_blue_id"])
    for match in (bye, cascade):
        assert score_rounds(client, match["id"], (10, 5))[0].status_code == 409  # 409, no 400
