"""Reglas de medallas y «sin pelea» sobre llaves armadas a mano, con el estado de cada combate fijo.

Cada escenario va en su propia categoría del torneo (con llave, `category_medals` solo mira los combates; sin llave, solo
las inscripciones), así que una sola prueba compara la tabla entera y muestra todos los desvíos juntos."""

from sqlalchemy import select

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


def build_bracket(db_session, category, size, specs):
    """Arma la llave de `category` con `specs` ({(ronda, slot): combate})."""
    bracket = Bracket(category_id=category.id, tournament_id=category.tournament_id, size=size)
    db_session.add(bracket)
    db_session.flush()
    created = {}
    for round_number, slot in sorted(specs, reverse=True):  # de la final hacia atrás, para enlazar `next_match_id`
        red, blue, winner, status, forfeited = specs[(round_number, slot)]
        following = created.get((round_number + 1, slot // 2))
        match = Match(
            bracket_id=bracket.id, round_number=round_number, slot=slot, athlete_red_id=red, athlete_blue_id=blue,
            winner_id=winner, status=status, forfeited_athlete_id=forfeited, next_match_id=following.id if following else None,
        )
        db_session.add(match)
        db_session.flush()
        created[(round_number, slot)] = match


def test_medals_and_without_fight_of_each_scenario(db_session, client, club, category, register_n_athletes):
    a = [r["athlete_id"] for r in register_n_athletes(client, club, category, 8)]
    semifinals = {(1, 0): fought(a[0], a[1], a[0]), (1, 1): fought(a[2], a[3], a[2])}
    brackets = {  # nombre → (tamaño, combates, (medallas, sin pelea) esperados)
        "llave peleada: el bronce es quien perdió peleando con el campeón en la semifinal": (
            4, {**semifinals, (2, 0): fought(a[0], a[2], a[0])}, ((a[0], a[2], a[1]), False)),
        "la final sin terminar no da medallas": (4, {**semifinals, (2, 0): (a[0], a[2], None, PENDING, None)}, ((None, None, None), False)),
        "la final sin combate no da medallas": (4, {**semifinals, (2, 0): NOBODY}, ((None, None, None), False)),
        "caso 1: quien se retira de la final conserva la plata": (
            4, {**semifinals, (2, 0): forfeit(a[0], a[2], a[2])}, ((a[0], a[2], a[1]), False)),
        "caso 2: el único combate de una llave de 2 con retiro da oro y plata": (
            2, {(1, 0): forfeit(a[0], a[1], a[1])}, ((a[0], a[1], None), False)),
        "caso 3: llave de 2 con el rival descalificado: solo oro, sin pelea": (
            2, {(1, 0): automatic_walkover(a[0], a[1], a[0])}, ((a[0], None, None), True)),
        "caso 4: el rival de semifinal del campeón descalificado: el bronce es de la otra semifinal": (
            4, {(1, 0): automatic_walkover(a[0], a[1], a[0]), (1, 1): fought(a[2], a[3], a[2]), (2, 0): fought(a[0], a[2], a[0])},
            ((a[0], a[2], a[3]), False)),
        "caso 5: quien se retira de la semifinal con el campeón no tiene medalla": (
            4, {(1, 0): forfeit(a[0], a[1], a[1]), (1, 1): fought(a[2], a[3], a[2]), (2, 0): fought(a[0], a[2], a[0])},
            ((a[0], a[2], a[3]), False)),
        "quien se retira de una semifinal es bronce si nadie perdió una peleando": (
            4, {(1, 0): bye(a[0]), (1, 1): forfeit(a[1], a[2], a[2]), (2, 0): fought(a[0], a[1], a[0])}, ((a[0], a[1], a[2]), False)),
        "caso 6: dos habilitados en la misma mitad de una llave de 8 son oro y plata": (
            8, {(2, 0): fought(a[0], a[1], a[0]), (2, 1): NOBODY, (3, 0): automatic_walkover(a[0], None, a[0])}, ((a[0], a[1], None), False)),
        "una semifinal ganada por walkovers en cascada da el bronce a la otra semifinal": (
            8, {(2, 0): automatic_walkover(a[0], None, a[0]), (2, 1): fought(a[4], a[6], a[4]), (3, 0): fought(a[0], a[4], a[0])},
            ((a[0], a[4], a[6]), False)),
        "caso 8: llave de 3 con el campeón del bye: el bronce es quien perdió la otra semifinal": (
            4, {(1, 0): bye(a[0]), (1, 1): fought(a[1], a[2], a[1]), (2, 0): fought(a[0], a[1], a[0])}, ((a[0], a[1], a[2]), False)),
        "un campeón que solo ganó por byes y walkovers automáticos es sin pelea": (
            4, {(1, 0): automatic_walkover(a[0], a[1], a[0]), (1, 1): NOBODY, (2, 0): automatic_walkover(a[0], None, a[0])},
            ((a[0], None, None), True)),
        # Sin rival en la final: el que se retiró en la semi del campeón es plata, y el campeón no es sin pelea.
        "un campeón que solo ganó por un retiro no es sin pelea": (
            4, {(1, 0): forfeit(a[0], a[1], a[1]), (1, 1): NOBODY, (2, 0): automatic_walkover(a[0], None, a[0])},
            ((a[0], a[1], None), False)),
        "caso 9: una llave donde todos están descalificados no tiene medallas": (
            4, {(1, 0): NOBODY, (1, 1): NOBODY, (2, 0): NOBODY}, ((None, None, None), False)),
    }
    without_bracket = {  # nombre → (estado del pesaje del único inscrito, esperado)
        "caso 7: el único inscrito habilitado sin llave es campeón sin pelea": (WeighInStatus.PENDING, ((a[0], None, None), True)),
        "caso 7: el único inscrito descalificado no tiene medallas": (WeighInStatus.DISQUALIFIED, ((None, None, None), False)),
        "caso 7: el único inscrito que no se presentó no tiene medallas": (WeighInStatus.NO_SHOW, ((None, None, None), False)),
    }
    free = iter(db_session.scalars(
        select(Category).where(Category.tournament_id == category["tournament_id"], Category.id != category["id"]).order_by(Category.id)
    ).all())
    free = (c for c in free if not c.is_festival)
    scenario_of = {}
    for name, (size, specs, _) in brackets.items():
        scenario_of[(target := next(free)).id] = name
        build_bracket(db_session, target, size, specs)
    for name, (status, _) in without_bracket.items():
        scenario_of[(target := next(free)).id] = name
        db_session.add(Registration(athlete_id=a[0], category_id=target.id, weigh_in_status=status))
    db_session.commit()

    found = {
        scenario_of[r.category.id]: (r.medals, r.without_fight)
        for r in category_medals([db_session.get(Category, category_id) for category_id in scenario_of])
    }

    assert found == {name: row[-1] for name, row in {**brackets, **without_bracket}.items()}
