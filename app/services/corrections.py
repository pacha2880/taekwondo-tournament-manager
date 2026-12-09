"""Corregir un combate ya cargado, con bitácora (tabla «Corregir un combate» de la 0.12.0 en docs/BACKLOG.md).

Solo admin, con el torneo `in_progress` (`finish` cierra las correcciones) y hasta `correction_window_minutes` después
del `finished_at` del combate. «El combate siguiente ya se peleó» = tiene rounds o no está `pending` (DECISIONS
2026-12-04). Bloquea el torneo y después el combate, como la 0.10.1. Hace flush, no commit: lo hace quien llama.
"""

from datetime import timedelta

from sqlalchemy.orm import Session

from app import clock
from app.models import Match, MatchCorrection, MatchPhase, MatchStatus, RoundScore, WinMethod
from app.schemas import MatchCorrectionCreate
from app.services.brackets import place_in_next_match


class CorrectionNotAllowed(Exception):
    """El combate no se puede corregir ahora (409)."""


class InvalidCorrection(Exception):
    """Los rounds o el ganador enviados no cuadran con las reglas (422)."""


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
    if match.finished_at is None or clock.utc_now().replace(tzinfo=None) - match.finished_at > window:
        raise CorrectionNotAllowed("Pasó el plazo para corregir este combate")


def _winner_of(match: Match, correction: MatchCorrectionCreate) -> int:
    """Valida los rounds contra el motivo y devuelve el ganador."""
    sides = (match.athlete_red_id, match.athlete_blue_id)
    rounds_to_win = match.bracket.rounds_to_win
    wins = {side: 0 for side in sides}
    deciding_round = None
    for number, scored in enumerate(correction.round_scores, start=1):
        if scored.red_points == scored.blue_points:
            raise InvalidCorrection(f"El round {number} no puede terminar en empate")
        wins[sides[0] if scored.red_points > scored.blue_points else sides[1]] += 1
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


def correct_match(db: Session, match: Match, correction: MatchCorrectionCreate, corrected_by: str) -> MatchCorrection:
    """Reemplaza el resultado entero del combate y anota en la bitácora el de justo antes.

    Se corrige un `finished` o un `walkover` con `forfeited_athlete_id` (retiro o descalificación de la mesa). 409 si
    no es ninguno de los dos (`walkover` automático, `bye`, `no_contest`, `pending`), si pasó el plazo o no tiene
    `finished_at`, o si cambia el ganador y el combate siguiente ya se peleó. 422 si los rounds no cuadran con
    `win_method` (ver la tabla); con `withdrawal` o `disqualification`, también si los rounds ya le dan `rounds_to_win`
    a un lado que no es `winner_id`. Si cambia el ganador, el nuevo ocupa su lugar en el combate siguiente con la marca
    de inspección de ese lado en `false`. `finished_at` no cambia.
    """
    previous = _snapshot(match)
    _require_correctable(match)
    winner_id = _winner_of(match, correction)

    next_match = db.get(Match, match.next_match_id) if match.next_match_id else None
    if winner_id != match.winner_id and next_match and (next_match.round_scores or next_match.status != MatchStatus.PENDING):
        raise CorrectionNotAllowed("El combate siguiente ya se peleó: no se puede cambiar el ganador")

    match.round_scores.clear()
    db.flush()  # libera los números de round antes de reinsertarlos (restricción única)
    for number, scored in enumerate(correction.round_scores, start=1):
        red_won = scored.red_points > scored.blue_points
        match.round_scores.append(
            RoundScore(
                round_number=number,
                red_points=scored.red_points,
                blue_points=scored.blue_points,
                round_winner_id=match.athlete_red_id if red_won else match.athlete_blue_id,
                recorded_by=corrected_by,
            )
        )

    by_points = correction.win_method == WinMethod.POINTS
    if winner_id != match.winner_id and next_match:
        is_red_side = match.slot % 2 == 0
        place_in_next_match(db, match, winner_id)
        if is_red_side:
            next_match.red_inspected = False
        else:
            next_match.blue_inspected = False
        if next_match.stored_phase == MatchPhase.READY:
            next_match.stored_phase = MatchPhase.CALLED
    match.winner_id = winner_id
    match.win_method = correction.win_method
    match.forfeited_athlete_id = None if by_points else _other_side(match, winner_id)
    match.result_recorded_by = None if by_points else corrected_by
    match.status = MatchStatus.FINISHED if by_points or correction.round_scores else MatchStatus.WALKOVER

    entry = MatchCorrection(match_id=match.id, corrected_by=corrected_by, corrected_at=clock.utc_now().replace(tzinfo=None), previous=previous)
    db.add(entry)
    db.flush()
    return entry


def _other_side(match: Match, athlete_id: int) -> int:
    return match.athlete_blue_id if athlete_id == match.athlete_red_id else match.athlete_red_id
