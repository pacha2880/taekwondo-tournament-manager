from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import clock
from app.models import Match, MatchPhase, MatchStatus, RoundScore
from app.services.brackets import advance_winner, place_in_next_match, resolve_pending_walkovers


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


def record_round(db: Session, match: Match, round_number: int, red_points: int, blue_points: int) -> RoundScore:
    """Registra un round (no puede empatar). El combate pasa a FINISHED, y el ganador avanza,
    recién al llegar a `bracket.rounds_to_win` rounds ganados.

    `round_number` tiene que ser el siguiente: así un reenvío (la respuesta se perdió por mala señal) se rechaza
    en vez de guardarse como el round siguiente."""
    if match.status == MatchStatus.FINISHED:
        raise MatchAlreadyFinished("El combate ya está finalizado")
    if match.status in (MatchStatus.BYE, MatchStatus.WALKOVER, MatchStatus.NO_CONTEST):
        raise MatchWithoutFight("Este combate no se pelea (pase directo, ganado sin pelear o sin combate): no admite rounds")
    if match.athlete_red_id is None or match.athlete_blue_id is None:
        raise MatchNotReady("El combate todavía no tiene ambos atletas definidos")
    next_round = db.scalar(select(func.count()).select_from(RoundScore).where(RoundScore.match_id == match.id)) + 1
    if round_number != next_round:
        raise RoundOutOfOrder(f"El round que sigue es el {next_round}, no el {round_number}; recargá el combate")
    if red_points == blue_points:
        raise TiedRound("Un round no puede terminar en empate")

    round_winner_id = match.athlete_red_id if red_points > blue_points else match.athlete_blue_id
    round_score = RoundScore(
        match_id=match.id,
        round_number=round_number,
        red_points=red_points,
        blue_points=blue_points,
        round_winner_id=round_winner_id,
    )
    db.add(round_score)
    db.flush()

    rounds_to_win = match.bracket.rounds_to_win
    red_wins = _rounds_won(db, match.id, match.athlete_red_id)
    blue_wins = _rounds_won(db, match.id, match.athlete_blue_id)
    if red_wins >= rounds_to_win or blue_wins >= rounds_to_win:
        match.status = MatchStatus.FINISHED
        match.finished_at = _now()
        match.winner_id = match.athlete_red_id if red_wins > blue_wins else match.athlete_blue_id
        advance_winner(db, match)
        resolve_pending_walkovers(db, match.bracket_id)

    db.commit()
    db.refresh(round_score)
    return round_score


class ForfeitNotAllowed(Exception):
    pass


class AthleteNotInMatch(Exception):
    pass


def record_forfeit(db: Session, match: Match, athlete_id: int) -> None:
    """El atleta no se presenta: el combate pasa a WALKOVER, gana el otro y avanza. Solo un combate pendiente, con
    sus dos atletas y sin rounds cargados."""
    if match.status != MatchStatus.PENDING:
        raise ForfeitNotAllowed("Solo se puede registrar el retiro en un combate pendiente")
    if match.athlete_red_id is None or match.athlete_blue_id is None:
        raise ForfeitNotAllowed("El combate todavía no tiene ambos atletas definidos")
    if match.round_scores:
        raise ForfeitNotAllowed("El combate ya tiene rounds cargados: no se puede registrar un retiro")
    if athlete_id not in (match.athlete_red_id, match.athlete_blue_id):
        raise AthleteNotInMatch("El atleta no es uno de los dos lados del combate")

    match.status = MatchStatus.WALKOVER
    match.finished_at = _now()
    match.forfeited_athlete_id = athlete_id
    match.winner_id = match.athlete_blue_id if athlete_id == match.athlete_red_id else match.athlete_red_id
    advance_winner(db, match)
    resolve_pending_walkovers(db, match.bracket_id)
    db.commit()


def revert_forfeit(db: Session, match: Match) -> None:
    """Deshace un retiro: el combate vuelve a PENDING y el ganador sale del combate siguiente, que tiene que seguir
    pendiente y sin rounds."""
    if match.status != MatchStatus.WALKOVER or match.forfeited_athlete_id is None:
        raise ForfeitNotAllowed("Este combate no tiene un retiro para deshacer")
    next_match = db.get(Match, match.next_match_id) if match.next_match_id else None
    if next_match and (next_match.status != MatchStatus.PENDING or next_match.round_scores):
        raise ForfeitNotAllowed("El ganador ya avanzó y su siguiente combate ya se resolvió o tiene rounds: no se puede deshacer el retiro")

    if next_match:  # pierde un lado: ya no puede estar llamado ni inspeccionado
        next_match.stored_phase = MatchPhase.PENDING
        next_match.red_inspected = next_match.blue_inspected = False
    place_in_next_match(db, match, None)
    match.status = MatchStatus.PENDING
    match.winner_id = None
    match.forfeited_athlete_id = None
    match.finished_at = None
    db.commit()


class PhaseChangeNotAllowed(Exception):
    pass


def _now():
    """Hora del servidor en UTC sin zona, como se guarda `finished_at`."""
    return clock.utc_now().replace(tzinfo=None)


def _require_not_started(match: Match, action: str) -> None:
    """Llamar, inspeccionar y deshacer el llamado solo valen para un combate pendiente que todavía no se peleó."""
    if match.status != MatchStatus.PENDING:
        raise PhaseChangeNotAllowed(f"El combate ya terminó: no se puede {action}")
    if match.round_scores:
        raise PhaseChangeNotAllowed(f"El combate ya tiene rounds cargados: no se puede {action}")


def call_match(db: Session, match: Match) -> None:
    """Llama el combate a la mesa de inspección: de `pending` a `called`, con sus dos atletas definidos."""
    _require_not_started(match, "llamar")
    if match.athlete_red_id is None or match.athlete_blue_id is None:
        raise PhaseChangeNotAllowed("El combate todavía no tiene ambos atletas definidos: no se puede llamar")
    if match.stored_phase != MatchPhase.PENDING:
        raise PhaseChangeNotAllowed("El combate ya fue llamado")
    match.stored_phase = MatchPhase.CALLED
    db.commit()


def undo_call(db: Session, match: Match) -> None:
    """Deshace el llamado: el combate vuelve a `pending` y se borran las marcas de inspección."""
    _require_not_started(match, "deshacer el llamado")
    if match.stored_phase == MatchPhase.PENDING:
        raise PhaseChangeNotAllowed("El combate no fue llamado")
    match.stored_phase = MatchPhase.PENDING
    match.red_inspected = match.blue_inspected = False
    db.commit()


def set_inspection(db: Session, match: Match, red_inspected: bool | None, blue_inspected: bool | None) -> None:
    """Marca o desmarca la inspección de cada lado (lo que es None no cambia). Con los dos lados inspeccionados el
    combate pasa solo a `ready`; si se desmarca uno, vuelve a `called`."""
    _require_not_started(match, "marcar la inspección")
    if match.stored_phase == MatchPhase.PENDING:
        raise PhaseChangeNotAllowed("El combate no fue llamado: no se puede marcar la inspección")
    if red_inspected is not None:
        match.red_inspected = red_inspected
    if blue_inspected is not None:
        match.blue_inspected = blue_inspected
    match.stored_phase = MatchPhase.READY if match.red_inspected and match.blue_inspected else MatchPhase.CALLED
    db.commit()
