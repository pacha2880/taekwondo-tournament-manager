from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api_docs import TAG_BRACKETS, errors
from app.auth import ADMIN_ONLY, OPTIONAL_TOKEN, is_admin_request
from app.database import commit_and_refresh, get_db
from app.models import Tournament
from app.schemas.base import Int4
from app.schemas.matches import BracketRead, ExhibitionBracketCreate
from app.schemas.results import ExhibitionCandidateRead
from app.services import exhibition
from app.services.access import get_tournament_with_results_or_404, get_visible_or_404
from app.services.brackets import read_bracket

router = APIRouter(prefix="/api/v1", tags=[TAG_BRACKETS])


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
    return exhibition.exhibition_candidates(db, get_tournament_with_results_or_404(db, tournament_id))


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
    return read_bracket(db, commit_and_refresh(db, exhibition.create_exhibition_bracket(db, tournament_id, payload)))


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
    tournament = get_visible_or_404(db, Tournament, tournament_id, is_admin)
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
    return read_bracket(db, exhibition.get_exhibition_bracket_or_404(db, bracket_id, is_admin))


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
    exhibition.delete_exhibition_bracket(db, bracket_id)
    db.commit()
