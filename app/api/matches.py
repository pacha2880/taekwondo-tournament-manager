from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api_docs import TAG_MATCHES, errors
from app.auth import ADMIN_ONLY, CONTROL_TABLE, INSPECTOR, require_api_admin, require_control_table
from app.database import get_db
from app.api.lifecycle import require_tournament_status
from app.api.tournaments import lock_tournament_or_404
from app.models import Match, MatchCorrection, TournamentStatus
from app.schemas import (
    ForfeitCreate,
    Int4,
    MatchCorrectionCreate,
    MatchCorrectionRead,
    MatchInspectionUpdate,
    MatchRead,
    RoundScoreCreate,
    RoundScoreRead,
)
from app.services.brackets import fill_athlete_details
from app.services.corrections import CorrectionNotAllowed, InvalidCorrection, correct_match
from app.services.scoring import (
    AthleteNotInMatch,
    ForfeitNotAllowed,
    MatchAlreadyFinished,
    MatchNotReady,
    MatchWithoutFight,
    PhaseChangeNotAllowed,
    RoundOutOfOrder,
    TiedRound,
    record_forfeit,
    call_match,
    record_round,
    revert_forfeit,
    set_inspection,
    undo_call,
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
    summary="Cargar el resultado de un round",
    description="Solo se pueden cargar resultados con el torneo en curso (409). Se envía el número del round y los puntos de cada lado. El número tiene que ser el siguiente al último guardado (1, 2, 3…); si no lo es, responde 409 y no guarda nada: así un reenvío (por ejemplo, porque la respuesta anterior se perdió) no queda guardado como el round siguiente. "
    "Gana el round el lado con más puntos; un round no puede terminar en empate (422). Cuando un atleta llega a `rounds_to_win` rounds ganados, el combate pasa a `finished` con `win_method` `points` y su ganador avanza a la siguiente ronda. Guarda quién cargó el round. Requiere token con el rol de mesa de control (`control_table`) o admin.",
    responses=errors({400: "El combate todavía no tiene a sus dos atletas definidos.", 404: "El combate no existe.", 409: "El torneo no está en curso, el combate ya terminó o no se pelea (pase directo, ganado sin pelear o sin combate), o el número de round no es el siguiente."}, auth=True),
)
def create_round_score(
    match_id: Int4, payload: RoundScoreCreate, db: Session = Depends(get_db), username: str = Depends(require_control_table)
):
    match = _lock_match_or_404(db, match_id)
    require_tournament_status(
        match.bracket.tournament, TournamentStatus.IN_PROGRESS, "Solo se pueden cargar resultados con el torneo en curso"
    )
    try:
        return record_round(db, match, payload.round_number, payload.red_points, payload.blue_points, username)
    except MatchNotReady as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (MatchAlreadyFinished, MatchWithoutFight, RoundOutOfOrder) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except TiedRound as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post(
    "/{match_id}/forfeit",
    response_model=MatchRead,
    summary="Registrar el retiro, el abandono o la descalificación de un atleta",
    description="Para cuando un atleta no se presenta, se lesiona o abandona (`win_method` `withdrawal`, el valor por defecto) o lo descalifica la mesa (`disqualification`; solo pierde ese combate, su inscripción y su pesaje no cambian). Solo con el torneo en curso, y con el combate pendiente y con sus dos atletas definidos (409); puede tener rounds cargados. Se envía el `athlete_id` del que se va; si no es uno de los dos lados del combate, responde 422. "
    "Sin rounds el combate pasa a `walkover`; con rounds cargados, a `finished` (perdió peleando) y los rounds quedan. Gana el otro atleta y avanza a la siguiente ronda; `forfeited_athlete_id` dice quién se fue. Funciona también en las llaves de exhibición. En los podios, un `walkover` en la final conserva la plata y en una semifinal no lleva bronce; un abandono con rounds cuenta como perdido peleando. Guarda quién lo registró, sin devolverlo. Para corregir un error, `DELETE` en la misma ruta. Requiere token con el rol de mesa de control (`control_table`) o admin.",
    responses=errors({404: "El combate no existe.", 409: "El torneo no está en curso, el combate no está pendiente o todavía no tiene a sus dos atletas definidos."}, auth=True),
)
def forfeit_match(match_id: Int4, payload: ForfeitCreate, db: Session = Depends(get_db), username: str = Depends(require_control_table)):
    match = _lock_match_or_404(db, match_id)
    require_tournament_status(
        match.bracket.tournament, TournamentStatus.IN_PROGRESS, "Solo se puede registrar un retiro con el torneo en curso"
    )
    try:
        record_forfeit(db, match, payload.athlete_id, payload.win_method, username)
    except ForfeitNotAllowed as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except AthleteNotInMatch as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _match_read(db, match)


@router.delete(
    "/{match_id}/forfeit",
    response_model=MatchRead,
    dependencies=CONTROL_TABLE,
    summary="Deshacer el retiro de un atleta",
    description="Deshace un retiro, abandono o descalificación registrado por error. Solo con el torneo en curso, y si el combate tiene un `forfeited_athlete_id` (`walkover` por retiro o `finished` por abandono con rounds); un `walkover` automático no se deshace (409). El combate vuelve a `pending`, sin ganador ni `win_method` y con los rounds que tenía, y el ganador sale de la siguiente ronda. Si los rounds cargados ya le dan `rounds_to_win` a un lado (pasa tras una corrección por retiro con el ganador ganando por puntos), responde 409: no hay retiro que deshacer. Si el combate siguiente ya se resolvió o tiene rounds cargados, responde 409 y no cambia nada. Requiere token con el rol de mesa de control (`control_table`) o admin.",
    responses=errors({404: "El combate no existe.", 409: "El torneo no está en curso, el combate no tiene un retiro para deshacer (o sus rounds ya dan la victoria por puntos) o el combate siguiente ya se resolvió o tiene rounds."}, auth=True),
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


@router.post(
    "/{match_id}/corrections",
    response_model=MatchRead,
    summary="Corregir el resultado de un combate ya cargado",
    description="Solo el admin. Reemplaza el resultado entero del combate (rounds, motivo y ganador) y anota en la bitácora quién, cuándo y el resultado de justo antes. "
    "Con `win_method` `points` (por defecto) el ganador sale de los rounds: ninguno puede empatar, el último es el que le da `rounds_to_win` a un lado y no antes, y un `winner_id` distinto al que sale es 422. Un `winner_id` que no es uno de los dos lados también es 422. Con `withdrawal` o `disqualification`, `winner_id` es obligatorio y los rounds pueden ser menos o ninguno (422 si ya le dan `rounds_to_win` al otro lado). "
    "Se corrige un combate `finished` o un `walkover` con `forfeited_athlete_id`; un pase directo, un `walkover` automático, un `no_contest` o un combate pendiente responden 409. "
    "Solo con el torneo en curso (`finish` cierra las correcciones) y hasta `correction_window_minutes` después de cargado el resultado (`finished_at`, que no cambia con la corrección); pasado el plazo, 409. "
    "Si cambia el ganador, el nuevo ocupa su lugar en el combate siguiente (con la inspección de ese lado en `false`) mientras ese combate no se haya peleado: si ya tiene rounds o no está pendiente, 409 y no cambia nada. El podio y el ranking se recalculan solos. Requiere token.",
    responses=errors({404: "El combate no existe.", 409: "El torneo no está en curso, el combate no tiene un resultado corregible, pasó el plazo o el combate siguiente ya se peleó."}, auth=True),
)
def create_match_correction(
    match_id: Int4, payload: MatchCorrectionCreate, db: Session = Depends(get_db), username: str = Depends(require_api_admin)
):
    match = _lock_match_or_404(db, match_id)
    require_tournament_status(
        match.bracket.tournament, TournamentStatus.IN_PROGRESS, "Solo se puede corregir un combate con el torneo en curso"
    )
    try:
        correct_match(db, match, payload, username)
    except CorrectionNotAllowed as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except InvalidCorrection as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    db.commit()
    return _match_read(db, match)


@router.get(
    "/{match_id}/corrections",
    response_model=list[MatchCorrectionRead],
    dependencies=ADMIN_ONLY,
    summary="Leer la bitácora de correcciones de un combate",
    description="Las correcciones del combate, de la más vieja a la más nueva: quién corrigió, cuándo (UTC) y el resultado de justo antes de cada una (`previous`). Solo el admin. Requiere token.",
    responses=errors({404: "El combate no existe."}, auth=True),
)
def list_match_corrections(match_id: Int4, db: Session = Depends(get_db)):
    _get_match_or_404(db, match_id)
    return db.scalars(
        select(MatchCorrection).where(MatchCorrection.match_id == match_id).order_by(MatchCorrection.corrected_at, MatchCorrection.id)
    ).all()


def _phase_change(db: Session, match_id: int, message: str, change) -> MatchRead:
    """Cambia la fase de un combate (con el torneo en curso) y lo devuelve; `change` lanza `PhaseChangeNotAllowed`."""
    match = _lock_match_or_404(db, match_id)
    require_tournament_status(match.bracket.tournament, TournamentStatus.IN_PROGRESS, message)
    try:
        change(match)
    except PhaseChangeNotAllowed as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _match_read(db, match)


@router.post(
    "/{match_id}/call",
    response_model=MatchRead,
    dependencies=CONTROL_TABLE,
    summary="Llamar un combate a la mesa de inspección",
    description="Pasa el combate de `phase` `pending` a `called`: los atletas van a la mesa de inspección, que es una sola para todas las áreas, y se pueden llamar varios combates a la vez. Solo con el torneo en curso, y con el combate pendiente, con sus dos atletas definidos y sin rounds cargados; si ya fue llamado, tiene rounds, terminó o le falta un atleta, responde 409. Requiere token con el rol de mesa de control (`control_table`) o admin.",
    responses=errors({404: "El combate no existe.", 409: "El torneo no está en curso, el combate ya fue llamado, ya tiene rounds o terminó, o todavía no tiene a sus dos atletas definidos."}, auth=True),
)
def call_match_to_inspection(match_id: Int4, db: Session = Depends(get_db)):
    return _phase_change(db, match_id, "Solo se puede llamar un combate con el torneo en curso", lambda match: call_match(db, match))


@router.delete(
    "/{match_id}/call",
    response_model=MatchRead,
    dependencies=CONTROL_TABLE,
    summary="Deshacer el llamado de un combate",
    description="Deshace un llamado (o una inspección) hecho por error: el combate vuelve a `phase` `pending` y las dos marcas de inspección a `false`. Solo con el torneo en curso, y mientras el combate no tenga rounds cargados ni haya terminado; si no fue llamado, responde 409. Requiere token con el rol de mesa de control (`control_table`) o admin.",
    responses=errors({404: "El combate no existe.", 409: "El torneo no está en curso, el combate no fue llamado, ya tiene rounds o terminó."}, auth=True),
)
def undo_match_call(match_id: Int4, db: Session = Depends(get_db)):
    return _phase_change(db, match_id, "Solo se puede deshacer un llamado con el torneo en curso", lambda match: undo_call(db, match))


@router.put(
    "/{match_id}/inspection",
    response_model=MatchRead,
    dependencies=INSPECTOR,
    summary="Marcar la inspección de los lados de un combate",
    description="Marca o desmarca como inspeccionado al lado rojo y al azul (`red_inspected`, `blue_inspected`); lo que no se envía no cambia. Cuando los dos lados están inspeccionados el combate pasa solo a `phase` `ready` (nadie lo marca a mano); si se desmarca uno, vuelve a `called`. Solo con el torneo en curso, y con el combate llamado (`called` o `ready`) y sin rounds cargados; si no, responde 409. Requiere token con el rol de inspector (`inspector`) o admin.",
    responses=errors({404: "El combate no existe.", 409: "El torneo no está en curso, el combate no fue llamado, ya tiene rounds o terminó."}, auth=True),
)
def set_match_inspection(match_id: Int4, payload: MatchInspectionUpdate, db: Session = Depends(get_db)):
    return _phase_change(
        db,
        match_id,
        "Solo se puede marcar la inspección con el torneo en curso",
        lambda match: set_inspection(db, match, payload.red_inspected, payload.blue_inspected),
    )
