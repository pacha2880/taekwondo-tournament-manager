from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Match, MatchPhase, MatchStatus, RoundScore, WinMethod
from app.clock import utc_now_naive
from app.services.brackets import advance_winner, next_match_of, place_in_next_match, resolve_pending_walkovers
from app.services.queue import is_pending


class MatchNotReady(Exception):
    pass


class MatchAlreadyFinished(Exception):
    pass


class MatchWithoutFight(Exception):
    pass


class TiedRound(Exception):
    pass


class RoundOutOfOrder(Exception):
    pass


def _rounds_won(db: Session, match_id: int, athlete_id: int) -> int:
    return db.scalar(
        select(func.count())
        .select_from(RoundScore)
        .where(RoundScore.match_id == match_id, RoundScore.round_winner_id == athlete_id)
    )


def record_round(
    db: Session, match: Match, round_number: int, red_points: int, blue_points: int, recorded_by: str | None = None
) -> RoundScore:
    if match.status == MatchStatus.FINISHED:
        raise MatchAlreadyFinished("El combate ya está finalizado")
    if match.status in (MatchStatus.BYE, MatchStatus.WALKOVER, MatchStatus.NO_CONTEST):
        raise MatchWithoutFight("Este combate no se pelea (pase directo, ganado sin pelear o sin combate): no admite rounds")
    if not match.has_both_athletes:
        raise MatchNotReady("El combate todavía no tiene ambos atletas definidos")
    rounds_loaded = db.scalar(select(func.count()).select_from(RoundScore).where(RoundScore.match_id == match.id))
    expected_round_number = rounds_loaded + 1
    if round_number != expected_round_number:
        raise RoundOutOfOrder(f"El round que sigue es el {expected_round_number}, no el {round_number}; recargá el combate")
    if red_points == blue_points:
        raise TiedRound("Un round no puede terminar en empate")

    round_score = RoundScore(
        match_id=match.id,
        round_number=round_number,
        red_points=red_points,
        blue_points=blue_points,
        round_winner_id=match.side_ahead(red_points, blue_points),
        recorded_by=recorded_by,
    )
    db.add(round_score)
    db.flush()

    rounds_to_win = match.bracket.rounds_to_win
    red_wins = _rounds_won(db, match.id, match.athlete_red_id)
    blue_wins = _rounds_won(db, match.id, match.athlete_blue_id)
    if red_wins >= rounds_to_win or blue_wins >= rounds_to_win:
        match.status = MatchStatus.FINISHED
        match.finished_at = utc_now_naive()
        match.win_method = WinMethod.POINTS
        match.winner_id = match.side_ahead(red_wins, blue_wins)
        advance_winner(db, match)
        resolve_pending_walkovers(db, match.bracket_id)

    db.commit()
    db.refresh(round_score)
    return round_score


class ForfeitNotAllowed(Exception):
    pass


class AthleteNotInMatch(Exception):
    pass


def record_forfeit(
    db: Session, match: Match, athlete_id: int, win_method: WinMethod = WinMethod.WITHDRAWAL, recorded_by: str | None = None
) -> None:
    if match.status != MatchStatus.PENDING:
        raise ForfeitNotAllowed("Solo se puede registrar el retiro en un combate pendiente")
    if not match.has_both_athletes:
        raise ForfeitNotAllowed("El combate todavía no tiene ambos atletas definidos")
    if athlete_id not in (match.athlete_red_id, match.athlete_blue_id):
        raise AthleteNotInMatch("El atleta no es uno de los dos lados del combate")

    match.status = MatchStatus.FINISHED if match.round_scores else MatchStatus.WALKOVER
    match.finished_at = utc_now_naive()
    match.win_method = win_method
    match.result_recorded_by = recorded_by
    match.forfeited_athlete_id = athlete_id
    match.winner_id = match.opponent_of(athlete_id)
    advance_winner(db, match)
    resolve_pending_walkovers(db, match.bracket_id)
    db.commit()


def _back_to_pending_since_it_loses_a_side(match: Match) -> None:
    match.stored_phase = MatchPhase.PENDING
    match.red_inspected = match.blue_inspected = False


def revert_forfeit(db: Session, match: Match) -> None:
    if match.forfeited_athlete_id is None or match.status not in (MatchStatus.WALKOVER, MatchStatus.FINISHED):
        raise ForfeitNotAllowed("Este combate no tiene un retiro para deshacer")
    rounds_to_win = match.bracket.rounds_to_win
    if any(_rounds_won(db, match.id, side) >= rounds_to_win for side in (match.athlete_red_id, match.athlete_blue_id)):
        raise ForfeitNotAllowed("Los rounds cargados ya le dan la victoria por puntos a un lado: no hay un retiro para deshacer")
    next_match = next_match_of(db, match)
    if next_match and not is_pending(next_match):
        raise ForfeitNotAllowed("El ganador ya avanzó y su siguiente combate ya se resolvió o tiene rounds: no se puede deshacer el retiro")

    if next_match:
        _back_to_pending_since_it_loses_a_side(next_match)
    place_in_next_match(db, match, None)
    match.status = MatchStatus.PENDING
    match.winner_id = match.forfeited_athlete_id = match.win_method = match.result_recorded_by = match.finished_at = None
    db.commit()


class PhaseChangeNotAllowed(Exception):
    pass


def _require_not_started(match: Match, action: str) -> None:
    if match.status != MatchStatus.PENDING:
        raise PhaseChangeNotAllowed(f"El combate ya terminó: no se puede {action}")
    if match.round_scores:
        raise PhaseChangeNotAllowed(f"El combate ya tiene rounds cargados: no se puede {action}")


def call_match(db: Session, match: Match) -> None:
    _require_not_started(match, "llamar")
    if not match.has_both_athletes:
        raise PhaseChangeNotAllowed("El combate todavía no tiene ambos atletas definidos: no se puede llamar")
    if match.stored_phase != MatchPhase.PENDING:
        raise PhaseChangeNotAllowed("El combate ya fue llamado")
    match.stored_phase = MatchPhase.CALLED
    db.commit()


def undo_call(db: Session, match: Match) -> None:
    _require_not_started(match, "deshacer el llamado")
    if match.stored_phase == MatchPhase.PENDING:
        raise PhaseChangeNotAllowed("El combate no fue llamado")
    match.stored_phase = MatchPhase.PENDING
    match.red_inspected = match.blue_inspected = False
    db.commit()


def set_inspection(db: Session, match: Match, red_inspected: bool | None, blue_inspected: bool | None) -> None:
    _require_not_started(match, "marcar la inspección")
    if match.stored_phase == MatchPhase.PENDING:
        raise PhaseChangeNotAllowed("El combate no fue llamado: no se puede marcar la inspección")
    if red_inspected is not None:
        match.red_inspected = red_inspected
    if blue_inspected is not None:
        match.blue_inspected = blue_inspected
    match.stored_phase = MatchPhase.READY if match.red_inspected and match.blue_inspected else MatchPhase.CALLED
    db.commit()
