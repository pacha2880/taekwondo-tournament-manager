from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.brackets import read_bracket
from app.api.lifecycle import is_hidden_from_public, require_in_progress_for_exhibition, require_results_known
from app.api.tournaments import get_tournament_or_404, get_visible_tournament_or_404, lock_tournament_or_404
from app.api_docs import TAG_BRACKETS, errors
from app.auth import ADMIN_ONLY, OPTIONAL_TOKEN, is_admin_request
from app.database import get_db
from app.models import Area, Athlete, Bracket
from app.schemas import BracketRead, ExhibitionBracketCreate, ExhibitionCandidateRead, Int4
from app.services.brackets import generate_exhibition_bracket
from app.services.queue import enqueue_exhibition, renumber_queues
from app.services.results import exhibition_candidates

router = APIRouter(prefix="/api/v1", tags=[TAG_BRACKETS])


def get_exhibition_bracket_or_404(db: Session, bracket_id: int, is_admin: bool) -> Bracket:
    bracket = db.get(Bracket, bracket_id)
    if not bracket or bracket.category_id is not None or (is_hidden_from_public(bracket.tournament) and not is_admin):
        raise HTTPException(status_code=404, detail="Llave de exhibición no encontrada")
    return bracket


@router.get(
    "/tournaments/{tournament_id}/exhibition-candidates",
    response_model=list[ExhibitionCandidateRead],
    dependencies=ADMIN_ONLY,
    summary="Candidatos a una llave de exhibición",
    description="Devuelve los campeones sin pelea del torneo, de los que sale cada llave de exhibición: el único inscrito "
    "habilitado de una categoría sin llave, o el campeón de una llave cuyas victorias fueron todas pases directos o "
    "walkovers automáticos (quien ganó por el retiro de su rival no lo es). Festival nunca. Cada uno trae su categoría y "
    "`exhibition_brackets`: en cuántas llaves de exhibición del torneo está. Un atleta campeón sin pelea en dos "
    "categorías aparece dos veces. Solo con el torneo en curso o finalizado. Requiere token.",
    responses=errors({404: "El torneo no existe.", 409: "El torneo todavía no empezó."}, auth=True),
)
def list_exhibition_candidates(tournament_id: Int4, db: Session = Depends(get_db)):
    tournament = get_tournament_or_404(db, tournament_id)
    require_results_known(tournament)
    return exhibition_candidates(db, tournament)


@router.post(
    "/tournaments/{tournament_id}/exhibition-brackets",
    response_model=BracketRead,
    status_code=201,
    dependencies=ADMIN_ONLY,
    summary="Armar una llave de exhibición",
    description="Sortea una llave de exhibición (sin categoría) con los atletas enviados, igual que las demás: separa "
    "clubes y da pases directos. Se envían 2 o más `athlete_ids` sin repetir (422 si no) y, si se quiere, un `name`; "
    "sin él, la llave es «Exhibición N». Todos tienen que ser campeones sin pelea del torneo (ver "
    "`exhibition-candidates`); si alguno no lo es, responde 422 con sus nombres. Un atleta puede estar en varias "
    "llaves. Se gana con 2 rounds y los combates se cargan con `POST /matches/{id}/rounds`. No suma al podio ni al "
    "ranking. `area_id` (opcional) es el área a cuya cola van, al final y por ronda, sus combates (422 si no existe o es de "
    "otro torneo); sin él van al final del área con menos carga. Los pases directos no entran a la cola. Solo "
    "con el torneo en curso. Requiere token.",
    responses=errors({404: "El torneo no existe.", 409: "El torneo no está en curso."}, auth=True),
)
def create_exhibition_bracket(tournament_id: Int4, payload: ExhibitionBracketCreate, db: Session = Depends(get_db)):
    tournament = lock_tournament_or_404(db, tournament_id)
    require_in_progress_for_exhibition(tournament)
    champions = {c.id for c in exhibition_candidates(db, tournament)}
    not_champions = [athlete_id for athlete_id in payload.athlete_ids if athlete_id not in champions]
    if not_champions:
        names = dict(db.execute(select(Athlete.id, Athlete.name).where(Athlete.id.in_(not_champions))).all())
        listed = ", ".join(names.get(athlete_id, str(athlete_id)) for athlete_id in not_champions)
        raise HTTPException(status_code=422, detail=f"No son campeones sin pelea de este torneo: {listed}")
    area = None
    if payload.area_id is not None:
        area = db.get(Area, payload.area_id)
        if area is None or area.tournament_id != tournament.id:
            raise HTTPException(status_code=422, detail="El área no existe en este torneo")
    bracket = generate_exhibition_bracket(db, tournament, payload.athlete_ids, payload.name)
    enqueue_exhibition(db, bracket, area)
    db.commit()
    db.refresh(bracket)
    return read_bracket(db, bracket)


@router.get(
    "/tournaments/{tournament_id}/exhibition-brackets",
    response_model=list[BracketRead],
    summary="Listar las llaves de exhibición de un torneo",
    description="Devuelve las llaves de exhibición del torneo con todos sus combates, en el orden en que se armaron. "
    "Es público, pero con el torneo en preparación (`draft`) sin token responde 404.",
    responses=errors({404: "El torneo no existe (o está en preparación y no se envió token)."}, auth=True),
    openapi_extra=OPTIONAL_TOKEN,
)
def list_exhibition_brackets(tournament_id: Int4, is_admin: bool = Depends(is_admin_request), db: Session = Depends(get_db)):
    tournament = get_visible_tournament_or_404(db, tournament_id, is_admin)
    return [read_bracket(db, bracket) for bracket in sorted(tournament.exhibition_brackets, key=lambda b: b.id)]


@router.get(
    "/exhibition-brackets/{bracket_id}",
    response_model=BracketRead,
    summary="Obtener una llave de exhibición",
    description="Devuelve la llave con todos sus combates. Es público, pero con el torneo en preparación (`draft`) sin "
    "token responde 404. Una llave de categoría no se obtiene acá: responde 404.",
    responses=errors({404: "La llave de exhibición no existe (o su torneo está en preparación y no se envió token)."}, auth=True),
    openapi_extra=OPTIONAL_TOKEN,
)
def get_exhibition_bracket(bracket_id: Int4, is_admin: bool = Depends(is_admin_request), db: Session = Depends(get_db)):
    return read_bracket(db, get_exhibition_bracket_or_404(db, bracket_id, is_admin))


@router.delete(
    "/exhibition-brackets/{bracket_id}",
    status_code=204,
    dependencies=ADMIN_ONLY,
    summary="Borrar una llave de exhibición",
    description="Borra la llave y sus combates (que salen de la cola de su área), solo con el torneo en curso y mientras ningún combate tenga rounds "
    "cargados (409). Requiere token.",
    responses=errors(
        {
            404: "La llave de exhibición no existe.",
            409: "El torneo no está en curso, o la llave ya tiene rounds cargados.",
        },
        auth=True,
    ),
)
def delete_exhibition_bracket(bracket_id: Int4, db: Session = Depends(get_db)):
    bracket = get_exhibition_bracket_or_404(db, bracket_id, is_admin=True)
    lock_tournament_or_404(db, bracket.tournament_id)
    # Se vuelve a leer con el torneo ya bloqueado: mientras esperaba, otro request pudo borrar la llave o cargarle rounds.
    bracket = db.get(Bracket, bracket_id, populate_existing=True)
    if not bracket:
        raise HTTPException(status_code=404, detail="Llave de exhibición no encontrada")
    require_in_progress_for_exhibition(bracket.tournament)
    if any(match.round_scores for match in bracket.matches):
        raise HTTPException(status_code=409, detail="La llave ya tiene rounds cargados: no se puede borrar")
    area_ids = {match.area_id for match in bracket.matches}
    db.delete(bracket)
    db.flush()
    renumber_queues(db, area_ids)
    db.commit()
