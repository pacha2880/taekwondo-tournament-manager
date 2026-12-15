import time
from collections.abc import AsyncIterator

import anyio
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app.api_docs import TAG_LIVE, errors
from app.auth import OPTIONAL_TOKEN, is_admin_request
from app.database import get_session_factory
from app.models import TournamentStatus
from app.schemas import Int4, LiveBoardRead
from app.services import live_board

router = APIRouter(prefix="/api/v1/tournaments", tags=[TAG_LIVE])

# Cada cuánto mira el stream si hubo un commit (solo compara un entero en memoria).
CHANGE_CHECK_SECONDS = 0.5
# Render corta toda respuesta a los 100 minutos; cerrar antes y dejar que el navegador reconecte solo es más prolijo.
STREAM_MAX_SECONDS = 30 * 60
RECONNECT_MILLISECONDS = 3000

_NOT_FOUND = "El torneo no existe (o está en preparación y no se envió token)."


async def _snapshot(tournament_id: int, session_factory) -> live_board.Snapshot:
    if live_board.is_fresh(tournament_id):
        return live_board.get_snapshot(tournament_id, session_factory)
    return await anyio.to_thread.run_sync(live_board.get_snapshot, tournament_id, session_factory)


async def visible_snapshot(
    tournament_id: Int4, is_admin: bool = Depends(is_admin_request), session_factory=Depends(get_session_factory)
) -> live_board.Snapshot:
    snapshot = await _snapshot(tournament_id, session_factory)
    board = snapshot.board
    if board is None or (board.status == TournamentStatus.DRAFT and not is_admin):
        raise HTTPException(status_code=404, detail="Torneo no encontrado")
    return snapshot


@router.get(
    "/{tournament_id}/live",
    response_model=LiveBoardRead,
    summary="Pantalla en vivo: foto de las áreas",
    description="Todo lo que muestra la pantalla pública, en una respuesta: cada área (tatami) con su color, su combate "
    "en curso (con `live`, el marcador del round que se está peleando, y `round_scores`, los rounds cerrados) y la cola "
    "de combates pendientes en orden. Es público, sin token. Para recibir los cambios al momento usar "
    "`GET /tournaments/{id}/live/stream`; esta foto sirve para empezar y como respaldo: si se pide con el `ETag` de la "
    "respuesta anterior en `If-None-Match` y nada cambió, responde 304 sin cuerpo (el navegador lo hace solo con "
    "`fetch(url, {cache: 'no-cache'})`). Los podios están en `GET /tournaments/{id}/podiums`. Un torneo en preparación "
    "(`draft`) sin token responde 404.",
    responses={304: {"description": "Nada cambió desde el `ETag` enviado en `If-None-Match`."}, **errors({404: _NOT_FOUND}, auth=True)},
    openapi_extra=OPTIONAL_TOKEN,
)
async def get_live_board(request: Request, snapshot: live_board.Snapshot = Depends(visible_snapshot)):
    headers = {"ETag": snapshot.etag, "Cache-Control": "no-cache"}
    if snapshot.etag in request.headers.get("if-none-match", ""):
        return Response(status_code=304, headers=headers)
    return Response(content=snapshot.body, media_type="application/json", headers=headers)


@router.get(
    "/{tournament_id}/live/stream",
    response_class=EventSourceResponse,
    summary="Pantalla en vivo: cambios al momento (SSE)",
    description="Stream de Server-Sent Events (`text/event-stream`) para la pantalla pública; en el navegador, "
    "`new EventSource(url)`. Es público, sin token. Eventos (en `data`, JSON):\n\n"
    "- `snapshot`: la foto completa, igual a `GET /tournaments/{id}/live`. Llega primero, y otra vez si cambian las "
    "áreas o el estado del torneo: reemplaza todo lo que se muestra.\n"
    "- `area`: un área entera (como cada elemento de `areas`) cuando cambia su combate en curso o su cola.\n"
    "- `score`: solo el marcador en vivo de un área: `area_id`, `match_id`, `round_number`, `red_points` y "
    "`blue_points`. Es el evento más frecuente.\n\n"
    "Cada pocos segundos sin cambios llega un comentario `: ping` (ignorarlo). El servidor cierra el stream a los 30 "
    "minutos y ante un corte de red o un reinicio; `EventSource` reconecta solo (a los 3 s) y vuelve a recibir "
    "`snapshot`, así que no se pierde nada. Un torneo en preparación (`draft`) sin token responde 404.",
    responses=errors({404: _NOT_FOUND}, auth=True, streaming=True),
    openapi_extra=OPTIONAL_TOKEN,
)
async def stream_live_board(
    tournament_id: Int4,
    snapshot: live_board.Snapshot = Depends(visible_snapshot),
    session_factory=Depends(get_session_factory),
) -> AsyncIterator[ServerSentEvent]:
    deadline = time.monotonic() + STREAM_MAX_SECONDS
    previous = None
    retry = RECONNECT_MILLISECONDS
    while True:
        for board_event in live_board.board_events(previous, snapshot.board):
            yield ServerSentEvent(event=board_event.name, data=board_event.data, retry=retry)
            retry = None
        previous = snapshot.board
        while live_board.current_version() == snapshot.version and time.monotonic() < deadline:
            await anyio.sleep(CHANGE_CHECK_SECONDS)
        if time.monotonic() >= deadline:
            return
        snapshot = await _snapshot(tournament_id, session_factory)
        if snapshot.board is None:
            return
