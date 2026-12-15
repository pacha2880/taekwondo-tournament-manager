from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Match, MatchStatus, RoundScore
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


def _require_fightable(match: Match) -> None:
    if match.status == MatchStatus.FINISHED:
        raise MatchAlreadyFinished("El combate ya está finalizado")
    if match.status in (MatchStatus.BYE, MatchStatus.WALKOVER, MatchStatus.NO_CONTEST):
        raise MatchWithoutFight("Este combate no se pelea (pase directo, ganado sin pelear o sin combate): no admite rounds")
    if match.athlete_red_id is None or match.athlete_blue_id is None:
        raise MatchNotReady("El combate todavía no tiene ambos atletas definidos")


def _require_next_round(db: Session, match: Match, round_number: int) -> None:
    """`round_number` tiene que ser el siguiente: así un reenvío (la respuesta se perdió por mala señal) se rechaza
    en vez de guardarse como el round siguiente."""
    next_round = db.scalar(select(func.count()).select_from(RoundScore).where(RoundScore.match_id == match.id)) + 1
    if round_number != next_round:
        raise RoundOutOfOrder(f"El round que sigue es el {next_round}, no el {round_number}; recargá el combate")


def record_round(db: Session, match: Match, round_number: int, red_points: int, blue_points: int) -> RoundScore:
    """Registra un round (no puede empatar). El combate pasa a FINISHED, y el ganador avanza,
    recién al llegar a `bracket.rounds_to_win` rounds ganados. Si estaba en vivo, el marcador vuelve a 0-0 para el
    round siguiente, o se apaga si el combate terminó."""
    _require_fightable(match)
    _require_next_round(db, match, round_number)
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
        match.winner_id = match.athlete_red_id if red_wins > blue_wins else match.athlete_blue_id
        advance_winner(db, match)
        resolve_pending_walkovers(db, match.bracket_id)
    if match.is_live:
        restart = None if match.status == MatchStatus.FINISHED else 0
        match.live_red_points = match.live_blue_points = restart

    db.commit()
    db.refresh(round_score)
    return round_score


class MatchNotOnArea(Exception):
    pass


class AreaBusy(Exception):
    pass


def set_live_score(db: Session, match: Match, round_number: int, red_points: int, blue_points: int) -> None:
    """Pone el combate en curso en su área con el marcador del round que se está peleando (puede ir empatado). La mesa
    manda el total cada vez que cambia; el round se cierra igual que siempre, con `record_round`."""
    _require_fightable(match)
    if match.area_id is None:
        raise MatchNotOnArea("Asigná el combate a un área antes de ponerlo en curso")
    busy = db.scalar(
        select(Match).where(Match.area_id == match.area_id, Match.live_red_points.is_not(None), Match.id != match.id)
    )
    if busy:
        raise AreaBusy(f"{match.area.name} ya tiene otro combate en curso: cerralo o sacalo del vivo antes")
    _require_next_round(db, match, round_number)
    match.live_red_points, match.live_blue_points = red_points, blue_points
    db.commit()


def clear_live_score(db: Session, match: Match) -> None:
    """Saca el combate del vivo (por ejemplo, se llamó por error); los rounds ya cargados no cambian."""
    match.live_red_points = match.live_blue_points = None
    db.commit()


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
    match.forfeited_athlete_id = athlete_id
    match.live_red_points = match.live_blue_points = None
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

    place_in_next_match(db, match, None)
    match.status = MatchStatus.PENDING
    match.winner_id = None
    match.forfeited_athlete_id = None
    db.commit()
