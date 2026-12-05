from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api_docs import TAG_MATCHES, errors
from app.auth import ADMIN_ONLY
from app.database import get_db
from app.api.lifecycle import require_tournament_status
from app.api.tournaments import lock_tournament_or_404
from app.models import Match, TournamentStatus
from app.schemas import ForfeitCreate, Int4, MatchRead, RoundScoreCreate, RoundScoreRead
from app.services.brackets import fill_athlete_details
from app.services.scoring import (
    AthleteNotInMatch,
    ForfeitNotAllowed,
    MatchAlreadyFinished,
    MatchNotReady,
    MatchWithoutFight,
    RoundOutOfOrder,
    TiedRound,
    record_forfeit,
    record_round,
    revert_forfeit,
)

router = APIRouter(prefix="/api/v1/matches", tags=[TAG_MATCHES])


def _get_match_or_404(db: Session, match_id: int) -> Match:
    match = db.get(Match, match_id)
    if not match:
        raise HTTPException(status_code=404, detail="Combate no encontrado")
    return match


def _lock_match_or_404(db: Session, match_id: int) -> Match:
    """Bloquea primero el torneo y después el combate (siempre en ese orden, como `finish`: en otro orden dos requests
    se esperarían uno al otro). Así el mismo round o retiro enviado dos veces a la vez se aplica una sola, y el segundo
    ve el combate ya cambiado."""
    match = _get_match_or_404(db, match_id)
    lock_tournament_or_404(db, match.bracket.tournament_id)
    # Se vuelve a leer con el torneo ya bloqueado: mientras esperaba, otro request pudo cambiar el combate.
    match = db.get(Match, match_id, populate_existing=True, with_for_update=True)
    if not match:
        raise HTTPException(status_code=404, detail="Combate no encontrado")
    return match


def _match_read(db: Session, match: Match) -> MatchRead:
    match_read = MatchRead.model_validate(match)
    fill_athlete_details(db, match.bracket.category_id, [match_read])
    return match_read


@router.get(
    "/{match_id}",
    response_model=MatchRead,
    summary="Obtener un combate",
    description="Devuelve un combate con el resultado de cada round cargado. Es público.",
    responses=errors({404: "El combate no existe."}),
)
def get_match(match_id: Int4, db: Session = Depends(get_db)):
    return _match_read(db, _get_match_or_404(db, match_id))


@router.post(
    "/{match_id}/rounds",
    response_model=RoundScoreRead,
    status_code=201,
    dependencies=ADMIN_ONLY,
    summary="Cargar el resultado de un round",
    description="Solo se pueden cargar resultados con el torneo en curso (409). Se envía el número del round y los puntos de cada lado. El número tiene que ser el siguiente al último guardado (1, 2, 3…); si no lo es, responde 409 y no guarda nada: así un reenvío (por ejemplo, porque la respuesta anterior se perdió) no queda guardado como el round siguiente. "
    "Gana el round el lado con más puntos; un round no puede terminar en empate (422). Cuando un atleta llega a `rounds_to_win` rounds ganados, el combate pasa a `finished` y su ganador avanza a la siguiente ronda. Requiere token.",
    responses=errors({400: "El combate todavía no tiene a sus dos atletas definidos.", 404: "El combate no existe.", 409: "El torneo no está en curso, el combate ya terminó o no se pelea (pase directo, ganado sin pelear o sin combate), o el número de round no es el siguiente."}, auth=True),
)
def create_round_score(match_id: Int4, payload: RoundScoreCreate, db: Session = Depends(get_db)):
    match = _lock_match_or_404(db, match_id)
    require_tournament_status(
        match.bracket.tournament, TournamentStatus.IN_PROGRESS, "Solo se pueden cargar resultados con el torneo en curso"
    )
    try:
        return record_round(db, match, payload.round_number, payload.red_points, payload.blue_points)
    except MatchNotReady as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (MatchAlreadyFinished, MatchWithoutFight, RoundOutOfOrder) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except TiedRound as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post(
    "/{match_id}/forfeit",
    response_model=MatchRead,
    dependencies=ADMIN_ONLY,
    summary="Registrar que un atleta no se presenta a su combate",
    description="Para cuando un atleta no se presenta (o se retira) antes de pelear. Solo con el torneo en curso, y con el combate pendiente, con sus dos atletas definidos y sin rounds cargados (409). Se envía el `athlete_id` del que no se presenta; si no es uno de los dos lados del combate, responde 422. "
    "El combate pasa a `walkover`, gana el otro atleta y avanza a la siguiente ronda; `forfeited_athlete_id` dice quién no se presentó. Funciona también en las llaves de exhibición. En los podios, quien se retira en la final conserva la plata y quien se retira en una semifinal no lleva bronce. Para corregir un error, `DELETE` en la misma ruta. Requiere token.",
    responses=errors({404: "El combate no existe.", 409: "El torneo no está en curso, el combate no está pendiente, todavía no tiene a sus dos atletas definidos o ya tiene rounds cargados."}, auth=True),
)
def forfeit_match(match_id: Int4, payload: ForfeitCreate, db: Session = Depends(get_db)):
    match = _lock_match_or_404(db, match_id)
    require_tournament_status(
        match.bracket.tournament, TournamentStatus.IN_PROGRESS, "Solo se puede registrar un retiro con el torneo en curso"
    )
    try:
        record_forfeit(db, match, payload.athlete_id)
    except ForfeitNotAllowed as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except AthleteNotInMatch as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _match_read(db, match)


@router.delete(
    "/{match_id}/forfeit",
    response_model=MatchRead,
    dependencies=ADMIN_ONLY,
    summary="Deshacer el retiro de un atleta",
    description="Deshace un retiro registrado por error. Solo con el torneo en curso, y si el combate es un `walkover` por retiro (con `forfeited_athlete_id`); un `walkover` automático no se deshace (409). El combate vuelve a `pending`, sin ganador, y el ganador sale de la siguiente ronda. Si el combate siguiente ya se resolvió o tiene rounds cargados, responde 409 y no cambia nada. Requiere token.",
    responses=errors({404: "El combate no existe.", 409: "El torneo no está en curso, el combate no tiene un retiro para deshacer o el combate siguiente ya se resolvió o tiene rounds."}, auth=True),
)
def undo_forfeit(match_id: Int4, db: Session = Depends(get_db)):
    match = _lock_match_or_404(db, match_id)
    require_tournament_status(
        match.bracket.tournament, TournamentStatus.IN_PROGRESS, "Solo se puede deshacer un retiro con el torneo en curso"
    )
    try:
        revert_forfeit(db, match)
    except ForfeitNotAllowed as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _match_read(db, match)
