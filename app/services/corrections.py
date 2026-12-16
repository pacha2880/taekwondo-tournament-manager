from datetime import timedelta

from sqlalchemy.orm import Session

from app.models import Match, MatchCorrection, MatchPhase, MatchStatus, RoundScore, WinMethod
from app.clock import utc_now_naive
from app.schemas import MatchCorrectionCreate
from app.services.brackets import next_match_of, place_in_next_match
from app.services.queue import is_pending


class CorrectionNotAllowed(Exception):
    pass


class InvalidCorrection(Exception):
    pass


def _snapshot(match: Match) -> dict:
    return {
        "status": match.status.value,
        "winner_id": match.winner_id,
        "win_method": match.win_method.value if match.win_method else None,
        "forfeited_athlete_id": match.forfeited_athlete_id,
        "round_scores": [
            {"round_number": r.round_number, "red_points": r.red_points, "blue_points": r.blue_points}
            for r in sorted(match.round_scores, key=lambda r: r.round_number)
        ],
    }


def _require_correctable(match: Match) -> None:
    is_forfeit = match.status == MatchStatus.WALKOVER and match.forfeited_athlete_id is not None
    if match.status != MatchStatus.FINISHED and not is_forfeit:
        raise CorrectionNotAllowed("Solo se corrige un combate con un resultado cargado (no un pase directo, un ganado sin pelear automático ni uno pendiente)")
    window = timedelta(minutes=match.bracket.tournament.correction_window_minutes)
    if match.finished_at is None or utc_now_naive() - match.finished_at > window:
        raise CorrectionNotAllowed("Pasó el plazo para corregir este combate")


def _winner_of(match: Match, correction: MatchCorrectionCreate) -> int:
    sides = (match.athlete_red_id, match.athlete_blue_id)
    rounds_to_win = match.bracket.rounds_to_win
    wins = {side: 0 for side in sides}
    deciding_round = None
    for number, scored in enumerate(correction.round_scores, start=1):
        if scored.red_points == scored.blue_points:
            raise InvalidCorrection(f"El round {number} no puede terminar en empate")
        wins[match.side_ahead(scored.red_points, scored.blue_points)] += 1
        if deciding_round is None and max(wins.values()) >= rounds_to_win:
            deciding_round = number
    if correction.winner_id is not None and correction.winner_id not in sides:
        raise InvalidCorrection("El ganador no es uno de los dos lados del combate")

    if correction.win_method == WinMethod.POINTS:
        if deciding_round is None:
            raise InvalidCorrection(f"Ningún lado llega a {rounds_to_win} rounds ganados")
        if deciding_round != len(correction.round_scores):
            raise InvalidCorrection("El combate ya estaba decidido antes del último round")
        winner_id = max(wins, key=wins.get)
        if correction.winner_id not in (None, winner_id):
            raise InvalidCorrection("El ganador enviado no es el que sale de los rounds")
        return winner_id

    if correction.winner_id is None:
        raise InvalidCorrection("Falta el ganador (`winner_id`)")
    if any(count >= rounds_to_win for side, count in wins.items() if side != correction.winner_id):
        raise InvalidCorrection("Los rounds ya le dan la victoria por puntos al otro lado")
    return correction.winner_id


def _free_the_unique_round_numbers_before_reinserting(db: Session) -> None:
    db.flush()


def correct_match(db: Session, match: Match, correction: MatchCorrectionCreate, corrected_by: str) -> MatchCorrection:
    previous = _snapshot(match)
    _require_correctable(match)
    winner_id = _winner_of(match, correction)

    next_match = next_match_of(db, match)
    next_match_already_fought = next_match is not None and not is_pending(next_match)
    if winner_id != match.winner_id and next_match_already_fought:
        raise CorrectionNotAllowed("El combate siguiente ya se peleó: no se puede cambiar el ganador")

    match.round_scores.clear()
    _free_the_unique_round_numbers_before_reinserting(db)
    for number, scored in enumerate(correction.round_scores, start=1):
        match.round_scores.append(
            RoundScore(
                round_number=number,
                red_points=scored.red_points,
                blue_points=scored.blue_points,
                round_winner_id=match.side_ahead(scored.red_points, scored.blue_points),
                recorded_by=corrected_by,
            )
        )

    by_points = correction.win_method == WinMethod.POINTS
    if winner_id != match.winner_id and next_match:
        place_in_next_match(db, match, winner_id)
        winner_goes_to_red_side = match.slot % 2 == 0
        if winner_goes_to_red_side:
            next_match.red_inspected = False
        else:
            next_match.blue_inspected = False
        if next_match.stored_phase == MatchPhase.READY:
            next_match.stored_phase = MatchPhase.CALLED
    match.winner_id = winner_id
    match.win_method = correction.win_method
    match.forfeited_athlete_id = None if by_points else match.opponent_of(winner_id)
    match.result_recorded_by = None if by_points else corrected_by
    match.status = MatchStatus.FINISHED if by_points or correction.round_scores else MatchStatus.WALKOVER

    entry = MatchCorrection(match_id=match.id, corrected_by=corrected_by, corrected_at=utc_now_naive(), previous=previous)
    db.add(entry)
    db.flush()
    return entry
