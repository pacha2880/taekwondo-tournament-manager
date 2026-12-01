"""Reglas de medallas y «sin pelea» sobre llaves armadas a mano, con el estado de cada combate fijo."""

import pytest

from app.models import Bracket, Category, Match, MatchStatus, Registration, WeighInStatus
from app.services.results import category_medals

FINISHED, WALKOVER, NO_CONTEST, BYE, PENDING = (
    MatchStatus.FINISHED,
    MatchStatus.WALKOVER,
    MatchStatus.NO_CONTEST,
    MatchStatus.BYE,
    MatchStatus.PENDING,
)


# Cada combate es (rojo, azul, ganador, estado, atleta que se retiró).
def fought(red, blue, winner):
    return red, blue, winner, FINISHED, None


def forfeit(red, blue, forfeited):
    """Retiro: `forfeited` no se presentó y gana el otro."""
    return red, blue, blue if forfeited == red else red, WALKOVER, forfeited


def automatic_walkover(red, blue, winner):
    """Gana sin pelear porque el rival está descalificado o no llegó."""
    return red, blue, winner, WALKOVER, None


def bye(athlete):
    return athlete, None, athlete, BYE, None


NOBODY = (None, None, None, NO_CONTEST, None)


@pytest.fixture()
def athletes(client, club, category, register_n_athletes):
    return [r["athlete_id"] for r in register_n_athletes(client, club, category, 8)]


@pytest.fixture()
def medals_of(db_session, category):
    """Arma la llave con `specs` ({(ronda, slot): combate}) y devuelve (medallas, sin pelea)."""

    def _medals(size, specs):
        bracket = Bracket(category_id=category["id"], tournament_id=category["tournament_id"], size=size)
        db_session.add(bracket)
        db_session.flush()
        created = {}
        for round_number, slot in sorted(specs, reverse=True):  # de la final hacia atrás, para enlazar `next_match_id`
            red, blue, winner, status, forfeited = specs[(round_number, slot)]
            match = Match(
                bracket_id=bracket.id,
                round_number=round_number,
                slot=slot,
                athlete_red_id=red,
                athlete_blue_id=blue,
                winner_id=winner,
                status=status,
                forfeited_athlete_id=forfeited,
                next_match_id=created[(round_number + 1, slot // 2)].id if (round_number + 1, slot // 2) in created else None,
            )
            db_session.add(match)
            db_session.flush()
            created[(round_number, slot)] = match
        db_session.commit()
        [result] = category_medals([db_session.get(Category, category["id"])])
        return result.medals, result.without_fight

    return _medals


def test_a_fought_bracket_gives_the_bronze_to_who_lost_fighting_the_champion_in_the_semifinal(athletes, medals_of):
    a = athletes
    specs = {
        (1, 0): fought(a[0], a[1], a[0]),
        (1, 1): fought(a[2], a[3], a[2]),
        (2, 0): fought(a[0], a[2], a[0]),
    }

    assert medals_of(4, specs) == ((a[0], a[2], a[1]), False)


def test_the_final_that_is_not_over_or_has_no_contest_gives_no_medals(athletes, medals_of):
    a = athletes
    semifinals = {(1, 0): fought(a[0], a[1], a[0]), (1, 1): fought(a[2], a[3], a[2])}

    assert medals_of(4, {**semifinals, (2, 0): (a[0], a[2], None, PENDING, None)}) == ((None, None, None), False)


def test_a_finalist_who_withdraws_from_the_final_keeps_the_silver(athletes, medals_of):  # caso 1
    a = athletes
    specs = {
        (1, 0): fought(a[0], a[1], a[0]),
        (1, 1): fought(a[2], a[3], a[2]),
        (2, 0): forfeit(a[0], a[2], a[2]),
    }

    medals, without_fight = medals_of(4, specs)

    assert (medals, without_fight) == ((a[0], a[2], a[1]), False)
    assert a[3] not in medals


def test_the_only_fight_of_a_bracket_of_two_withdrawn_gives_gold_and_silver(athletes, medals_of):  # caso 2
    a = athletes

    assert medals_of(2, {(1, 0): forfeit(a[0], a[1], a[1])}) == ((a[0], a[1], None), False)


def test_a_bracket_of_two_with_a_disqualified_rival_has_only_gold_and_is_without_fight(athletes, medals_of):  # caso 3
    a = athletes

    assert medals_of(2, {(1, 0): automatic_walkover(a[0], a[1], a[0])}) == ((a[0], None, None), True)


def test_the_champion_whose_semifinal_rival_was_disqualified_gives_the_bronze_to_the_other_semifinal(
    athletes, medals_of
):  # caso 4
    a = athletes
    specs = {
        (1, 0): automatic_walkover(a[0], a[1], a[0]),
        (1, 1): fought(a[2], a[3], a[2]),
        (2, 0): fought(a[0], a[2], a[0]),
    }

    assert medals_of(4, specs) == ((a[0], a[2], a[3]), False)


def test_who_withdraws_from_a_semifinal_against_the_champion_gets_no_medal(athletes, medals_of):  # caso 5
    a = athletes
    specs = {
        (1, 0): forfeit(a[0], a[1], a[1]),
        (1, 1): fought(a[2], a[3], a[2]),
        (2, 0): fought(a[0], a[2], a[0]),
    }

    medals, _ = medals_of(4, specs)

    assert medals == (a[0], a[2], a[3])
    assert a[1] not in medals


def test_who_withdraws_from_a_semifinal_gets_the_bronze_when_nobody_lost_one_fighting(athletes, medals_of):
    a = athletes
    specs = {
        (1, 0): bye(a[0]),
        (1, 1): forfeit(a[1], a[2], a[2]),
        (2, 0): fought(a[0], a[1], a[0]),
    }

    assert medals_of(4, specs) == ((a[0], a[1], a[2]), False)


def test_two_enabled_athletes_in_the_same_half_of_a_bracket_of_eight_get_gold_and_silver(athletes, medals_of):  # caso 6
    a = athletes
    specs = {
        (2, 0): fought(a[0], a[1], a[0]),
        (2, 1): NOBODY,
        (3, 0): automatic_walkover(a[0], None, a[0]),
    }

    assert medals_of(8, specs) == ((a[0], a[1], None), False)


def test_a_semifinal_won_by_cascade_walkover_gives_the_bronze_to_the_other_semifinal(athletes, medals_of):
    a = athletes
    specs = {
        (2, 0): automatic_walkover(a[0], None, a[0]),
        (2, 1): fought(a[4], a[6], a[4]),
        (3, 0): fought(a[0], a[4], a[0]),
    }

    assert medals_of(8, specs) == ((a[0], a[4], a[6]), False)


def test_a_bracket_of_three_with_the_bye_champion_gives_the_bronze_to_who_lost_the_other_semifinal(
    athletes, medals_of
):  # caso 8
    a = athletes
    specs = {
        (1, 0): bye(a[0]),
        (1, 1): fought(a[1], a[2], a[1]),
        (2, 0): fought(a[0], a[1], a[0]),
    }

    assert medals_of(4, specs) == ((a[0], a[1], a[2]), False)


def test_a_champion_whose_wins_were_all_byes_and_automatic_walkovers_is_without_fight(athletes, medals_of):
    a = athletes
    specs = {
        (1, 0): automatic_walkover(a[0], a[1], a[0]),
        (1, 1): NOBODY,
        (2, 0): automatic_walkover(a[0], None, a[0]),
    }

    assert medals_of(4, specs) == ((a[0], None, None), True)


def test_a_champion_who_won_only_by_a_withdrawal_is_not_without_fight(athletes, medals_of):
    a = athletes
    specs = {
        (1, 0): forfeit(a[0], a[1], a[1]),
        (1, 1): NOBODY,
        (2, 0): automatic_walkover(a[0], None, a[0]),
    }

    assert medals_of(4, specs) == ((a[0], a[1], None), False)  # sin rival en la final: el que se retiró en la semi del campeón es plata


def test_a_bracket_where_everyone_is_disqualified_has_no_medals(athletes, medals_of):  # caso 9
    specs = {(1, 0): NOBODY, (1, 1): NOBODY, (2, 0): NOBODY}

    assert medals_of(4, specs) == ((None, None, None), False)


def test_the_only_enabled_registrant_without_a_bracket_is_champion_without_a_fight(
    db_session, client, club, category, register_n_athletes
):  # caso 7
    [registration] = register_n_athletes(client, club, category, 1)

    [result] = category_medals([db_session.get(Category, category["id"])])

    assert (result.medals, result.without_fight) == ((registration["athlete_id"], None, None), True)


@pytest.mark.parametrize("status", [WeighInStatus.DISQUALIFIED, WeighInStatus.NO_SHOW])
def test_the_only_registrant_disqualified_has_no_medals(db_session, client, club, category, register_n_athletes, status):
    [registration] = register_n_athletes(client, club, category, 1)
    db_session.get(Registration, registration["id"]).weigh_in_status = status
    db_session.commit()

    [result] = category_medals([db_session.get(Category, category["id"])])

    assert (result.medals, result.without_fight) == ((None, None, None), False)
