"""Invariantes que la base tiene que cumplir después de cualquier secuencia de requests.

Leen la base directamente (no la API) para no depender de lo que la API elige mostrar. Cada función devuelve la lista
de violaciones en texto, vacía si todo está bien: así un test unitario puede armar datos rotos a mano y ver que se
detectan.
"""

from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Bracket,
    Category,
    Match,
    MatchStatus,
    Registration,
    RoundScore,
    Tournament,
    TournamentStatus,
    WeighInStatus,
)
from tests.chaos.rules import (
    DISQUALIFIED_WEIGH_IN,
    MATCH_STATUSES_WITHOUT_PENDING,
    athlete_fits,
    next_power_of_two,
    weight_fits,
)

LIFECYCLE = [
    TournamentStatus.DRAFT,
    TournamentStatus.REGISTRATION_OPEN,
    TournamentStatus.WEIGH_IN,
    TournamentStatus.IN_PROGRESS,
    TournamentStatus.FINISHED,
]
BEFORE_WEIGH_IN = (TournamentStatus.DRAFT, TournamentStatus.REGISTRATION_OPEN)
STARTED = (TournamentStatus.IN_PROGRESS, TournamentStatus.FINISHED)
UNDECIDED_WEIGH_IN = (WeighInStatus.PENDING, WeighInStatus.FAILED_FIRST, WeighInStatus.SECOND_ALLOWED)


def find_violations(db: Session) -> list[str]:
    violations = []
    for tournament in db.scalars(select(Tournament).order_by(Tournament.id)):
        violations += registration_violations(db, tournament)
        violations += weigh_in_violations(db, tournament)
        violations += bracket_violations(db, tournament)
    return violations


def registration_violations(db: Session, tournament: Tournament) -> list[str]:
    registrations = _registrations(db, tournament)
    violations = []
    per_athlete = Counter((r.athlete_id, r.category.discipline) for r in registrations)
    violations += [
        f"torneo {tournament.id}: el atleta {athlete_id} tiene {count} inscripciones de {discipline.value}"
        for (athlete_id, discipline), count in per_athlete.items()
        if count > 1
    ]
    if tournament.status != TournamentStatus.FINISHED:
        for registration in registrations:
            if not athlete_fits(registration.athlete, registration.category):
                violations.append(
                    f"torneo {tournament.id} ({tournament.status.value}): la inscripción {registration.id} ya no encaja "
                    f"en «{registration.category.name}»"
                )
    return violations


def weigh_in_violations(db: Session, tournament: Tournament) -> list[str]:
    violations = []
    for registration in _registrations(db, tournament):
        problem = _weigh_in_problem(registration, tournament.status)
        if problem:
            violations.append(
                f"torneo {tournament.id} ({tournament.status.value}): inscripción {registration.id} en "
                f"{registration.weigh_in_status.value} (pesos {registration.first_weight_kg}, "
                f"{registration.second_weight_kg}): {problem}"
            )
    return violations


def _weigh_in_problem(registration: Registration, tournament_status: TournamentStatus) -> str | None:
    status = registration.weigh_in_status
    first, second = registration.first_weight_kg, registration.second_weight_kg

    def fits(weight):
        return weight is not None and weight_fits(weight, registration.category)

    if (registration.category.is_festival or registration.category.is_poomsae) != (status == WeighInStatus.NOT_REQUIRED):
        return "Festival y poomsae, y solo ellos, no se pesan"
    if tournament_status in BEFORE_WEIGH_IN and status not in (WeighInStatus.PENDING, WeighInStatus.NOT_REQUIRED):
        return "se pesó antes del Pesaje"
    if tournament_status in STARTED and status in UNDECIDED_WEIGH_IN:
        return "el pesaje quedó sin decidir con el torneo empezado"
    if status in (WeighInStatus.PENDING, WeighInStatus.NO_SHOW, WeighInStatus.NOT_REQUIRED):
        return None if first is None and second is None else "tiene pesos sin haberse pesado"
    if status in (WeighInStatus.FAILED_FIRST, WeighInStatus.SECOND_ALLOWED):
        return None if first is not None and not fits(first) and second is None else "no coincide con el primer peso"
    if status == WeighInStatus.CLEARED:
        ok = (fits(first) and second is None) or (first is not None and not fits(first) and fits(second))
        return None if ok else "habilitado sin un peso que entre"
    if status == WeighInStatus.DISQUALIFIED:
        ok = first is not None and not fits(first) and (second is None or not fits(second))
        return None if ok else "descalificado con un peso que entra"
    return f"estado desconocido {status}"


def bracket_violations(db: Session, tournament: Tournament) -> list[str]:
    violations = []
    brackets = {b.category_id: b for b in db.scalars(select(Bracket).join(Category).where(Category.tournament_id == tournament.id))}
    registrations_by_category = {}
    for registration in _registrations(db, tournament):
        registrations_by_category.setdefault(registration.category_id, []).append(registration)
    # Solo hace falta mirar las categorías con llave o con 2 o más inscritos: ~200 categorías, casi todas vacías.
    for category in sorted(tournament.categories, key=lambda c: c.id):
        bracket = brackets.get(category.id)
        registrations = registrations_by_category.get(category.id, [])
        if bracket is None and len(registrations) < 2:
            continue
        should_have_bracket = (
            tournament.status in STARTED and not category.is_festival and not category.is_poomsae and len(registrations) >= 2
        )
        where = f"torneo {tournament.id} ({tournament.status.value}), categoría {category.id}"
        if bracket is None:
            if should_have_bracket:
                violations.append(f"{where}: falta la llave ({len(registrations)} inscritos)")
            continue
        if not should_have_bracket:
            violations.append(f"{where}: tiene llave y no debería ({len(registrations)} inscritos)")
            continue
        violations += [f"{where}: {problem}" for problem in _bracket_problems(db, bracket, registrations)]
        if tournament.status == TournamentStatus.FINISHED:
            violations += [
                f"{where}: combate {m.id} sigue {m.status.value} con el torneo finalizado"
                for m in bracket.matches
                if m.status not in MATCH_STATUSES_WITHOUT_PENDING
            ]
    return violations


def _bracket_problems(db: Session, bracket: Bracket, registrations: list[Registration]) -> list[str]:
    problems = []
    matches = sorted(bracket.matches, key=lambda m: (m.round_number, m.slot))
    by_id = {m.id: m for m in matches}
    athletes = {r.athlete_id for r in registrations}
    disqualified = {r.athlete_id for r in registrations if r.weigh_in_status in DISQUALIFIED_WEIGH_IN}

    if bracket.size != next_power_of_two(len(registrations)):
        problems.append(f"size {bracket.size} con {len(registrations)} inscritos")
    num_rounds = bracket.size.bit_length() - 1
    for round_number in range(1, num_rounds + 1):
        slots = sorted(m.slot for m in matches if m.round_number == round_number)
        if slots != list(range(bracket.size >> round_number)):
            problems.append(f"ronda {round_number} con slots {slots}")
    first_round = {a for m in matches if m.round_number == 1 for a in (m.athlete_red_id, m.athlete_blue_id) if a}
    if first_round != athletes:
        problems.append(f"la primera ronda tiene {sorted(first_round)} y los inscritos son {sorted(athletes)}")

    for match in matches:
        problems += [f"combate {match.id}: {p}" for p in _match_problems(db, match, by_id, disqualified, bracket)]
    return problems


def _match_problems(db: Session, match: Match, by_id: dict, disqualified: set[int], bracket: Bracket) -> list[str]:
    problems = []
    red, blue, winner = match.athlete_red_id, match.athlete_blue_id, match.winner_id
    sides = [a for a in (red, blue) if a is not None]
    rounds = db.scalars(select(RoundScore).where(RoundScore.match_id == match.id).order_by(RoundScore.round_number)).all()
    rounds_to_win = bracket.category.rounds_to_win
    final_round = bracket.size.bit_length() - 1

    expected_next = None
    if match.round_number < final_round:
        expected_next = next(
            (m.id for m in by_id.values() if m.round_number == match.round_number + 1 and m.slot == match.slot // 2),
            None,
        )
    if match.next_match_id != expected_next:
        problems.append(f"next_match_id {match.next_match_id}, debería ser {expected_next}")
    if winner is not None and winner not in sides:
        problems.append(f"ganó {winner}, que no pelea este combate")
    if winner is not None and winner in disqualified:
        problems.append(f"ganó el descalificado {winner}")
    if [r.round_number for r in rounds] != list(range(1, len(rounds) + 1)):
        problems.append(f"rounds numerados {[r.round_number for r in rounds]}")
    for r in rounds:
        expected = red if r.red_points > r.blue_points else blue
        if r.red_points == r.blue_points or r.round_winner_id != expected:
            problems.append(f"round {r.round_number} {r.red_points}-{r.blue_points} con ganador {r.round_winner_id}")
    wins = Counter(r.round_winner_id for r in rounds)

    if match.status == MatchStatus.PENDING:
        if winner is not None or any(count >= rounds_to_win for count in wins.values()):
            problems.append("pendiente con ganador")
    elif match.status == MatchStatus.FINISHED and match.forfeited_athlete_id is not None:  # abandono con rounds
        if len(sides) != 2 or winner is None or not rounds or wins[_other(match, winner)] >= rounds_to_win:
            problems.append(f"abandono mal registrado ({dict(wins)})")
    elif match.status == MatchStatus.FINISHED:
        if len(sides) != 2 or winner is None or wins[winner] != rounds_to_win or wins[_other(match, winner)] >= rounds_to_win:
            problems.append(f"finalizado sin {rounds_to_win} rounds ganados por el ganador ({dict(wins)})")
    else:
        if rounds:
            problems.append(f"{match.status.value} con rounds cargados")
        if match.status == MatchStatus.BYE and (len(sides) != 1 or winner != sides[0]):
            problems.append("pase directo mal armado")
        if match.status == MatchStatus.WALKOVER and winner is None:
            problems.append("walkover sin ganador")
        if match.status == MatchStatus.NO_CONTEST and winner is not None:
            problems.append("sin combate pero con ganador")
    if match.forfeited_athlete_id is not None:
        if (
            match.status not in (MatchStatus.WALKOVER, MatchStatus.FINISHED)
            or bool(rounds) != (match.status == MatchStatus.FINISHED)
            or match.forfeited_athlete_id not in sides
            or winner != _other(match, match.forfeited_athlete_id)
        ):
            problems.append(f"retiro de {match.forfeited_athlete_id} mal registrado (ganó {winner}, {match.status.value})")

    if match.next_match_id is not None:
        next_match = by_id.get(match.next_match_id)
        if next_match is not None:
            arrived = next_match.athlete_red_id if match.slot % 2 == 0 else next_match.athlete_blue_id
            if arrived != winner:
                problems.append(f"su ganador {winner} no llegó al combate {next_match.id} (llegó {arrived})")
    return problems


def _other(match: Match, athlete_id: int) -> int | None:
    return match.athlete_blue_id if athlete_id == match.athlete_red_id else match.athlete_red_id


def _registrations(db: Session, tournament: Tournament) -> list[Registration]:
    return db.scalars(
        select(Registration).join(Category).where(Category.tournament_id == tournament.id).order_by(Registration.id)
    ).all()


def lifecycle_regression(previous: TournamentStatus, current: TournamentStatus) -> str | None:
    if LIFECYCLE.index(current) < LIFECYCLE.index(previous):
        return f"el estado retrocedió de {previous.value} a {current.value}"
    return None
