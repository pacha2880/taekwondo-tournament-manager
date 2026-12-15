"""Los invariantes del modo caos detectan datos rotos (si no, el caos pasaría en verde sin revisar nada).

Corren en la suite diaria: son rápidos y no usan Hypothesis.
"""

from sqlalchemy import select

from app.models import Bracket, Match, MatchStatus, Registration, Tournament, TournamentStatus, WeighInStatus
from tests.chaos.invariants import find_violations, lifecycle_regression


def started_category(client, club, category, register_n_athletes, generate_bracket):
    register_n_athletes(client, club, category, 3)
    return generate_bracket(client, category).json()


def violations_after(db_session, change):
    db_session.expire_all()
    change()
    db_session.flush()
    return find_violations(db_session)


def test_a_played_tournament_has_no_violations(client, db_session, club, category, register_n_athletes, generate_bracket, score_rounds):
    bracket = started_category(client, club, category, register_n_athletes, generate_bracket)
    for match in bracket["matches"]:
        if match["status"] == "pending" and match["athlete_red_id"] and match["athlete_blue_id"]:
            score_rounds(client, match["id"], (5, 1), (5, 1))
    assert find_violations(db_session) == []


def test_detects_weigh_in_before_the_weigh_in_stage(client, db_session, club, category, register_n_athletes):
    registration_id = register_n_athletes(client, club, category, 1)[0]["id"]

    def clear_early():
        db_session.get(Registration, registration_id).weigh_in_status = WeighInStatus.CLEARED

    assert any("antes del Pesaje" in v for v in violations_after(db_session, clear_early))


def test_detects_an_athlete_registered_twice_in_a_tournament(client, db_session, club, category, register_n_athletes, find_category):
    registration = register_n_athletes(client, club, category, 1)[0]
    other = find_category(category["tournament_id"], "male", "Cadete", "41.1–45 kg")

    def register_again():
        db_session.add(Registration(athlete_id=registration["athlete_id"], category_id=other["id"]))

    assert any("2 inscripciones" in v for v in violations_after(db_session, register_again))


def test_detects_a_registration_that_no_longer_fits(client, db_session, club, category, register_n_athletes):
    registration = register_n_athletes(client, club, category, 1)[0]

    def change_year():
        tournament = db_session.get(Tournament, category["tournament_id"])
        tournament.date = tournament.date.replace(year=tournament.date.year + 5)

    assert any("ya no encaja" in v for v in violations_after(db_session, change_year))
    assert registration


def test_detects_a_winner_who_did_not_fight(client, db_session, club, category, register_n_athletes, generate_bracket):
    bracket = started_category(client, club, category, register_n_athletes, generate_bracket)
    final = max(bracket["matches"], key=lambda m: m["round_number"])
    # Un inscrito real (Postgres exige que el atleta exista) que todavía no llegó a la final.
    stranger = next(
        r.athlete_id
        for r in db_session.scalars(select(Registration).where(Registration.category_id == category["id"]))
        if r.athlete_id not in (final["athlete_red_id"], final["athlete_blue_id"])
    )

    def crown_a_stranger():
        db_session.get(Match, final["id"]).winner_id = stranger

    assert any("no pelea este combate" in v for v in violations_after(db_session, crown_a_stranger))


def test_detects_a_missing_bracket(client, db_session, club, category, register_n_athletes, generate_bracket):
    started_category(client, club, category, register_n_athletes, generate_bracket)

    def drop_bracket():
        db_session.delete(db_session.scalar(select(Bracket).where(Bracket.category_id == category["id"])))

    assert any("falta la llave" in v for v in violations_after(db_session, drop_bracket))


def test_detects_a_finished_match_without_rounds(client, db_session, club, category, register_n_athletes, generate_bracket):
    bracket = started_category(client, club, category, register_n_athletes, generate_bracket)
    match = next(m for m in bracket["matches"] if m["status"] == "pending" and m["athlete_red_id"] and m["athlete_blue_id"])

    def finish_without_fighting():
        db_match = db_session.get(Match, match["id"])
        db_match.status = MatchStatus.FINISHED
        db_match.winner_id = match["athlete_red_id"]

    assert any("rounds ganados" in v for v in violations_after(db_session, finish_without_fighting))


def test_detects_a_lifecycle_going_back():
    assert lifecycle_regression(TournamentStatus.IN_PROGRESS, TournamentStatus.WEIGH_IN)
    assert lifecycle_regression(TournamentStatus.WEIGH_IN, TournamentStatus.IN_PROGRESS) is None
