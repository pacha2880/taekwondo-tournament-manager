from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.clock import utc_now_naive
from app.models import Match, MatchPhase, MatchStatus, RoundScore, TournamentStatus, WinMethod
from app.schemas.matches import ForfeitCreate, MatchInspectionUpdate, RoundScoreCreate
from app.services.access import lock_and_reread_or_404, require_status
from app.services.brackets import advance_winner, next_match_of, place_in_next_match, resolve_pending_walkovers
from app.services.queue import return_to_queue

NOT_BOTH_ATHLETES = "El combate todavía no tiene ambos atletas definidos"


def lock_match_in_progress(db: Session, match_id: int, not_in_progress: str) -> Match:
    match, tournament = lock_and_reread_or_404(db, Match, match_id, with_for_update=True)
    require_status(tournament, TournamentStatus.IN_PROGRESS, not_in_progress)
    return match


def _rounds_won(db: Session, match_id: int, athlete_id: int) -> int:
    return db.scalar(
        select(func.count())
        .select_from(RoundScore)
        .where(RoundScore.match_id == match_id, RoundScore.round_winner_id == athlete_id)
    )


def record_round(db: Session, match_id: int, payload: RoundScoreCreate, recorded_by: str) -> RoundScore:
    match = lock_match_in_progress(db, match_id, "Solo se pueden cargar resultados con el torneo en curso")
    if match.status == MatchStatus.FINISHED:
        raise HTTPException(409, "El combate ya está finalizado")
    if match.status in (MatchStatus.BYE, MatchStatus.WALKOVER, MatchStatus.NO_CONTEST):
        raise HTTPException(409, "Este combate no se pelea (pase directo, ganado sin pelear o sin combate): no admite rounds")
    if not match.has_both_athletes:
        raise HTTPException(400, NOT_BOTH_ATHLETES)
    rounds_loaded = db.scalar(select(func.count()).select_from(RoundScore).where(RoundScore.match_id == match.id))
    expected_round_number = rounds_loaded + 1
    if payload.round_number != expected_round_number:
        raise HTTPException(
            409, f"El round que sigue es el {expected_round_number}, no el {payload.round_number}; recargá el combate"
        )
    if payload.red_points == payload.blue_points:
        raise HTTPException(422, "Un round no puede terminar en empate")

    round_score = RoundScore(
        match_id=match.id,
        round_number=payload.round_number,
        red_points=payload.red_points,
        blue_points=payload.blue_points,
        round_winner_id=match.side_ahead(payload.red_points, payload.blue_points),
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
    return round_score


def record_forfeit(db: Session, match_id: int, payload: ForfeitCreate, recorded_by: str) -> Match:
    match = lock_match_in_progress(db, match_id, "Solo se puede registrar un retiro con el torneo en curso")
    if match.status != MatchStatus.PENDING:
        raise HTTPException(409, "Solo se puede registrar el retiro en un combate pendiente")
    if not match.has_both_athletes:
        raise HTTPException(409, NOT_BOTH_ATHLETES)
    if payload.athlete_id not in (match.athlete_red_id, match.athlete_blue_id):
        raise HTTPException(422, "El atleta no es uno de los dos lados del combate")

    match.status = MatchStatus.FINISHED if match.round_scores else MatchStatus.WALKOVER
    match.finished_at = utc_now_naive()
    match.win_method = payload.win_method
    match.result_recorded_by = recorded_by
    match.forfeited_athlete_id = payload.athlete_id
    match.winner_id = match.opponent_of(payload.athlete_id)
    advance_winner(db, match)
    resolve_pending_walkovers(db, match.bracket_id)
    return match


def _back_to_pending_since_it_loses_a_side(match: Match) -> None:
    match.stored_phase = MatchPhase.PENDING
    match.red_inspected = match.blue_inspected = False


def undo_forfeit(db: Session, match_id: int) -> Match:
    match = lock_match_in_progress(db, match_id, "Solo se puede deshacer un retiro con el torneo en curso")
    if match.forfeited_athlete_id is None or match.status not in (MatchStatus.WALKOVER, MatchStatus.FINISHED):
        raise HTTPException(409, "Este combate no tiene un retiro para deshacer")
    rounds_to_win = match.bracket.rounds_to_win
    if any(_rounds_won(db, match.id, side) >= rounds_to_win for side in (match.athlete_red_id, match.athlete_blue_id)):
        raise HTTPException(409, "Los rounds cargados ya le dan la victoria por puntos a un lado: no hay un retiro para deshacer")
    next_match = next_match_of(db, match)
    if next_match and not next_match.not_started:
        raise HTTPException(409, "El ganador ya avanzó y su siguiente combate ya se resolvió o tiene rounds: no se puede deshacer el retiro")

    if next_match:
        _back_to_pending_since_it_loses_a_side(next_match)
    place_in_next_match(db, match, None)
    match.status = MatchStatus.PENDING
    match.winner_id = match.forfeited_athlete_id = match.win_method = match.result_recorded_by = match.finished_at = None
    if match.area_id is None:
        return_to_queue(db, match, next_match)
    return match


def _require_not_started(match: Match, action: str) -> None:
    if match.status != MatchStatus.PENDING:
        raise HTTPException(409, f"El combate ya terminó: no se puede {action}")
    if match.round_scores:
        raise HTTPException(409, f"El combate ya tiene rounds cargados: no se puede {action}")


def call_match(db: Session, match_id: int) -> Match:
    match = lock_match_in_progress(db, match_id, "Solo se puede llamar un combate con el torneo en curso")
    _require_not_started(match, "llamar")
    if not match.has_both_athletes:
        raise HTTPException(409, "El combate todavía no tiene ambos atletas definidos: no se puede llamar")
    if match.stored_phase != MatchPhase.PENDING:
        raise HTTPException(409, "El combate ya fue llamado")
    match.stored_phase = MatchPhase.CALLED
    return match


def undo_call(db: Session, match_id: int) -> Match:
    match = lock_match_in_progress(db, match_id, "Solo se puede deshacer un llamado con el torneo en curso")
    _require_not_started(match, "deshacer el llamado")
    if match.stored_phase == MatchPhase.PENDING:
        raise HTTPException(409, "El combate no fue llamado")
    match.stored_phase = MatchPhase.PENDING
    match.red_inspected = match.blue_inspected = False
    return match


def set_inspection(db: Session, match_id: int, payload: MatchInspectionUpdate) -> Match:
    match = lock_match_in_progress(db, match_id, "Solo se puede marcar la inspección con el torneo en curso")
    _require_not_started(match, "marcar la inspección")
    if match.stored_phase == MatchPhase.PENDING:
        raise HTTPException(409, "El combate no fue llamado: no se puede marcar la inspección")
    if payload.red_inspected is not None:
        match.red_inspected = payload.red_inspected
    if payload.blue_inspected is not None:
        match.blue_inspected = payload.blue_inspected
    match.stored_phase = MatchPhase.READY if match.red_inspected and match.blue_inspected else MatchPhase.CALLED
    return match
