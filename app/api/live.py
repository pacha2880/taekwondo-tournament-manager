from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api_docs import TAG_LIVE, errors
from app.auth import OPTIONAL_TOKEN, is_admin_request
from app.database import get_db, get_session_factory
from app.models import Athlete, Club, Tournament
from app.schemas.areas import LiveBoardRead
from app.schemas.base import Int4
from app.schemas.matches import ScheduledMatchRead
from app.services import live_board, live_stream
from app.services.access import get_or_404, get_visible_or_404

router = APIRouter(prefix="/api/v1", tags=[TAG_LIVE])

_TOURNAMENT_NOT_FOUND = "El torneo no existe (o está en preparación y no se envió token)."
_JSON_ERROR_CONTENT = {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}}


def _stream_errors_documented_as_json(codes: dict[int, str]) -> dict:
    documented = {code: response["description"] for code, response in errors(codes, auth=True).items()}
    return {code: {"description": text, "content": _JSON_ERROR_CONTENT} for code, text in documented.items()}


async def visible_snapshot(
    tournament_id: Int4, is_admin: bool = Depends(is_admin_request), session_factory=Depends(get_session_factory)
) -> live_board.Snapshot:
    return await live_stream.visible_snapshot_or_404(tournament_id, is_admin, session_factory)


@router.get(
    "/tournaments/{tournament_id}/live",
    response_model=LiveBoardRead,
    summary="Pantalla en vivo: foto de las áreas",
    description="Todo lo que muestra la pantalla pública, en una respuesta: cada área con su color, su combate en "
    "curso (el que ya tiene rounds cargados, con `round_scores`) y la cola de combates pendientes en orden, con la fase "
    "y la hora estimada de cada uno. No hay marcador en vivo: la mesa carga cada round al terminarlo. Es público, sin "
    "token. Para recibir los cambios al momento usar `GET /tournaments/{id}/live/stream`; esta foto sirve para "
    "empezar y como respaldo: si se pide con el `ETag` de la respuesta anterior en `If-None-Match` y nada cambió, "
    "responde 304 sin cuerpo (el navegador lo hace solo con `fetch(url, {cache: 'no-cache'})`). Los podios están en "
    "`GET /tournaments/{id}/podiums`. Un torneo en preparación (`draft`) sin token responde 404.",
    responses={
        304: {"description": "Nada cambió desde el `ETag` enviado en `If-None-Match`."},
        **errors({404: _TOURNAMENT_NOT_FOUND}, auth=True),
    },
    openapi_extra=OPTIONAL_TOKEN,
)
async def get_live_board(request: Request, snapshot: live_board.Snapshot = Depends(visible_snapshot)):
    headers = {"ETag": snapshot.etag, "Cache-Control": "no-cache"}
    if snapshot.etag in request.headers.get("if-none-match", ""):
        return Response(status_code=304, headers=headers)
    return Response(content=snapshot.body, media_type="application/json", headers=headers)


@router.get(
    "/tournaments/{tournament_id}/live/stream",
    response_class=StreamingResponse,
    summary="Pantalla en vivo: cambios al momento (SSE)",
    description="Stream de Server-Sent Events (`text/event-stream`) para la pantalla pública; en el navegador, "
    "`new EventSource(url)`. Es público, sin token. Eventos (en `data`, JSON):\n\n"
    "- `snapshot`: la foto completa, igual a `GET /tournaments/{id}/live`. Llega primero, y otra vez si cambian las "
    "áreas o el estado del torneo, o si el cliente quedó muy atrás: reemplaza todo lo que se muestra.\n"
    "- `area`: un área entera (como cada elemento de `areas`) cuando cambia su combate en curso o su cola; reemplaza "
    "al área con ese `id`.\n\n"
    "Cada 15 segundos sin cambios llega un comentario `: ping` (ignorarlo). El servidor cierra el stream a los 30 "
    "minutos y ante un corte de red o un reinicio; `EventSource` reconecta solo (a los 3 s) y vuelve a recibir "
    "`snapshot`, así que no se pierde nada. Un torneo en preparación (`draft`) sin token responde 404.",
    responses={
        200: {"description": "El stream de eventos.", "content": {"text/event-stream": {"schema": {"type": "string"}}}},
        **_stream_errors_documented_as_json({404: _TOURNAMENT_NOT_FOUND}),
    },
    openapi_extra=OPTIONAL_TOKEN,
)
async def stream_live_board(
    tournament_id: Int4,
    snapshot: live_board.Snapshot = Depends(visible_snapshot),
    session_factory=Depends(get_session_factory),
) -> StreamingResponse:
    return StreamingResponse(
        live_stream.sse_frames(tournament_id, snapshot, session_factory),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get(
    "/tournaments/{tournament_id}/athletes/{athlete_id}/matches",
    response_model=list[ScheduledMatchRead],
    summary="Mis combates: los de un atleta",
    description="Los combates del atleta en el torneo (de categoría y de exhibición) con su área, su número en la cola, "
    "su hora estimada, su fase y su resultado, por área y número. Un combate aparece cuando el atleta ya está en él (el "
    "de la ronda siguiente, cuando llega). Los pases directos no aparecen; los `walkover`, sí. Es público, sin token, "
    "y solo trae el nombre completo y el club de los atletas. Antes de iniciar el torneo la lista está vacía. Un "
    "torneo en preparación (`draft`) sin token responde 404.",
    responses=errors({404: "El torneo o el atleta no existe (o el torneo está en preparación y no se envió token)."}, auth=True),
    openapi_extra=OPTIONAL_TOKEN,
)
def list_athlete_matches(
    tournament_id: Int4, athlete_id: Int4, is_admin: bool = Depends(is_admin_request), db: Session = Depends(get_db)
):
    tournament = get_visible_or_404(db, Tournament, tournament_id, is_admin)
    get_or_404(db, Athlete, athlete_id)
    return live_board.matches_of_athletes(db, tournament, [athlete_id])


@router.get(
    "/tournaments/{tournament_id}/clubs/{club_id}/matches",
    response_model=list[ScheduledMatchRead],
    summary="Mis combates: los de un club",
    description="Los combates de todos los atletas del club en el torneo, con lo mismo que "
    "`GET /tournaments/{id}/athletes/{athlete_id}/matches`; un combate entre dos atletas del club aparece una vez. "
    "Es público, sin token. Antes de iniciar el torneo la lista está vacía. Un torneo en preparación (`draft`) sin "
    "token responde 404.",
    responses=errors({404: "El torneo o el club no existe (o el torneo está en preparación y no se envió token)."}, auth=True),
    openapi_extra=OPTIONAL_TOKEN,
)
def list_club_matches(
    tournament_id: Int4, club_id: Int4, is_admin: bool = Depends(is_admin_request), db: Session = Depends(get_db)
):
    tournament = get_visible_or_404(db, Tournament, tournament_id, is_admin)
    get_or_404(db, Club, club_id)
    return live_board.matches_of_club(db, tournament, club_id)
