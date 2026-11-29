"""Reglas del podio sobre llaves armadas a mano, con el estado de cada combate fijo."""

import pytest

from app.models import Bracket, Category, Match, MatchStatus, Registration, WeighInStatus
from app.services.results import category_medals

FINISHED, WALKOVER, NO_CONTEST, BYE = (
    MatchStatus.FINISHED,
    MatchStatus.WALKOVER,
    MatchStatus.NO_CONTEST,
    MatchStatus.BYE,
)


@pytest.fixture()
def athletes(client, club, category, register_n_athletes):
    return [r["athlete_id"] for r in register_n_athletes(client, club, category, 8)]


@pytest.fixture()
def medals_of(db_session, category):
    """Arma la llave con `specs` ({(ronda, slot): (rojo, azul, ganador, estado)}) y devuelve (medallas, sin pelea)."""

    def _medals(size, specs):
        bracket = Bracket(category_id=category["id"], tournament_id=category["tournament_id"], size=size)
        db_session.add(bracket)
        db_session.flush()
        created = {}
        for round_number, slot in sorted(specs, reverse=True):  # de la final hacia atrás, para enlazar `next_match_id`
            red, blue, winner, status = specs[(round_number, slot)]
            match = Match(
                bracket_id=bracket.id,
                round_number=round_number,
                slot=slot,
                athlete_red_id=red,
                athlete_blue_id=blue,
                winner_id=winner,
                status=status,
                next_match_id=created[(round_number + 1, slot // 2)].id if (round_number + 1, slot // 2) in created else None,
            )
            db_session.add(match)
            db_session.flush()
            created[(round_number, slot)] = match
        db_session.commit()
        [result] = category_medals([db_session.get(Category, category["id"])])
        return result.medals, result.without_fight

    return _medals


def test_the_bronze_is_who_lost_fighting_the_champion_in_the_semifinal(athletes, medals_of):
    a = athletes
    specs = {
        (1, 0): (a[0], a[1], a[0], FINISHED),
        (1, 1): (a[2], a[3], a[2], FINISHED),
        (2, 0): (a[0], a[2], a[0], FINISHED),
    }

    assert medals_of(4, specs) == ((a[0], a[2], a[1]), False)


@pytest.mark.parametrize("status, blue", [(BYE, None), (WALKOVER, "disqualified")])
def test_if_the_champion_had_no_real_rival_in_the_semifinal_the_bronze_lost_fighting_the_other_one(
    athletes, medals_of, status, blue
):
    a = athletes
    specs = {
        (1, 0): (a[0], a[1] if blue else None, a[0], status),
        (1, 1): (a[2], a[3], a[3], FINISHED),
        (2, 0): (a[0], a[3], a[0], FINISHED),
    }

    assert medals_of(4, specs) == ((a[0], a[3], a[2]), False)


def test_two_enabled_athletes_who_meet_in_a_semifinal_get_gold_and_silver_and_no_bronze(athletes, medals_of):
    a = athletes
    specs = {
        (2, 0): (a[0], a[1], a[0], FINISHED),
        (2, 1): (None, None, None, NO_CONTEST),
        (3, 0): (a[0], None, a[0], WALKOVER),
    }

    assert medals_of(8, specs) == ((a[0], a[1], None), False)


def test_a_finalist_who_withdraws_from_the_final_gives_the_silver_to_who_lost_to_the_champion_in_the_semifinal(
    athletes, medals_of
):
    a = athletes
    specs = {
        (2, 0): (a[0], a[1], a[0], FINISHED),
        (2, 1): (a[2], a[3], a[2], FINISHED),
        (3, 0): (a[0], a[2], a[0], WALKOVER),  # a[2] no se presentó
    }

    assert medals_of(8, specs) == ((a[0], a[1], a[3]), False)


def test_a_semifinalist_who_withdraws_against_the_champion_gives_the_bronze_to_who_lost_the_other_semifinal(
    athletes, medals_of
):
    a = athletes
    specs = {
        (2, 0): (a[0], a[1], a[0], WALKOVER),  # a[1] no se presentó
        (2, 1): (a[2], a[3], a[2], FINISHED),
        (3, 0): (a[0], a[2], a[0], FINISHED),
    }

    assert medals_of(8, specs) == ((a[0], a[2], a[3]), False)


def test_a_semifinal_won_by_cascade_walkover_gives_the_bronze_to_the_other_semifinal(athletes, medals_of):
    a = athletes
    specs = {
        (1, 0): (a[0], a[1], a[0], FINISHED),
        (1, 1): (a[2], a[3], None, NO_CONTEST),
        (1, 2): (a[4], a[5], a[4], FINISHED),
        (1, 3): (a[6], a[7], a[6], FINISHED),
        (2, 0): (a[0], None, a[0], WALKOVER),
        (2, 1): (a[4], a[6], a[4], FINISHED),
        (3, 0): (a[0], a[4], a[0], FINISHED),
    }

    assert medals_of(8, specs) == ((a[0], a[4], a[6]), False)


def test_an_athlete_who_did_not_show_up_never_gets_a_medal(athletes, medals_of):
    a = athletes
    specs = {
        (1, 0): (a[0], a[1], a[0], WALKOVER),  # a[1] no se presentó
        (1, 1): (a[2], a[3], a[2], FINISHED),
        (2, 0): (a[0], a[2], a[0], FINISHED),
    }

    medals, _ = medals_of(4, specs)

    assert medals == (a[0], a[2], a[3])
    assert a[1] not in medals


def test_the_only_registrant_who_did_not_show_up_has_no_medals(db_session, client, club, category, register_n_athletes):
    [registration] = register_n_athletes(client, club, category, 1)
    db_session.get(Registration, registration["id"]).weigh_in_status = WeighInStatus.NO_SHOW
    db_session.commit()

    [result] = category_medals([db_session.get(Category, category["id"])])

    assert (result.medals, result.without_fight) == ((None, None, None), False)
