import asyncio
import time
from collections.abc import AsyncIterator

import anyio
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.athletes import get_athlete_or_404
from app.api.clubs import get_club_or_404
from app.api.tournaments import get_visible_tournament_or_404
from app.api_docs import TAG_LIVE, errors
from app.auth import OPTIONAL_TOKEN, is_admin_request
from app.database import get_db, get_session_factory
from app.models import Athlete, Bracket, Match, MatchStatus, Tournament, TournamentStatus
from app.schemas import Int4, LiveBoardRead, ScheduledMatchRead
from app.services import live_board

router = APIRouter(prefix="/api/v1", tags=[TAG_LIVE])

CHANGE_CHECK_SECONDS = 0.2
_RENDER_CUTS_ANY_RESPONSE_AT_SECONDS = 100 * 60
STREAM_MAX_SECONDS = 30 * 60
assert STREAM_MAX_SECONDS < _RENDER_CUTS_ANY_RESPONSE_AT_SECONDS
RECONNECT_MILLISECONDS = 3000
PING_SECONDS = 15

_TOURNAMENT_NOT_FOUND = "El torneo no existe (o está en preparación y no se envió token)."
_JSON_ERROR_CONTENT = {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}}


def _stream_errors_documented_as_json(codes: dict[int, str]) -> dict:
    documented = {code: response["description"] for code, response in errors(codes, auth=True).items()}
    return {code: {"description": text, "content": _JSON_ERROR_CONTENT} for code, text in documented.items()}


_snapshot_builds_in_flight: dict[int, asyncio.Future] = {}


async def _snapshot_shared_by_concurrent_streams(tournament_id: int, session_factory) -> live_board.Snapshot:
    if live_board.is_fresh(tournament_id):
        return live_board.get_snapshot(tournament_id, session_factory)
    build = _snapshot_builds_in_flight.get(tournament_id)
    if build is None:
        build = asyncio.ensure_future(anyio.to_thread.run_sync(live_board.get_snapshot, tournament_id, session_factory))
        _snapshot_builds_in_flight[tournament_id] = build
        build.add_done_callback(lambda _: _snapshot_builds_in_flight.pop(tournament_id, None))
    return await asyncio.shield(build)


_waiters_and_seen_version: dict[asyncio.Future, int] = {}
_shared_version_poller: asyncio.Task | None = None


async def _poll_version_and_wake_waiters_behind() -> None:
    while True:
        await asyncio.sleep(CHANGE_CHECK_SECONDS)
        version = live_board.current_version()
        for waiter, seen in list(_waiters_and_seen_version.items()):
            if seen != version and not waiter.done():
                waiter.set_result(None)


async def _wait_for_change(seen_version: int, timeout: float) -> None:
    global _shared_version_poller
    loop = asyncio.get_running_loop()
    waiter = loop.create_future()
    _waiters_and_seen_version[waiter] = seen_version
    if _shared_version_poller is None or _shared_version_poller.done() or _shared_version_poller.get_loop() is not loop:
        _shared_version_poller = loop.create_task(_poll_version_and_wake_waiters_behind())
    try:
        await asyncio.wait_for(waiter, timeout)
    except asyncio.TimeoutError:
        pass
    finally:
        _waiters_and_seen_version.pop(waiter, None)
        if not _waiters_and_seen_version:
            _shared_version_poller.cancel()


async def visible_snapshot(
    tournament_id: Int4, is_admin: bool = Depends(is_admin_request), session_factory=Depends(get_session_factory)
) -> live_board.Snapshot:
    snapshot = await _snapshot_shared_by_concurrent_streams(tournament_id, session_factory)
    board = snapshot.board
    if board is None or (board.status == TournamentStatus.DRAFT and not is_admin):
        raise HTTPException(status_code=404, detail="Torneo no encontrado")
    return snapshot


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
    async def handwritten_sse_frames() -> AsyncIterator[bytes]:
        deadline = time.monotonic() + STREAM_MAX_SECONDS
        previous, current = None, snapshot
        yield f"retry: {RECONNECT_MILLISECONDS}\n\n".encode()
        while True:
            for board_event in live_board.events_between(tournament_id, previous, current):
                yield board_event.frame
            previous = current
            while live_board.current_version() == current.version:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return
                await _wait_for_change(current.version, min(PING_SECONDS, remaining))
                if live_board.current_version() == current.version and time.monotonic() < deadline:
                    yield b": ping\n\n"
            current = await _snapshot_shared_by_concurrent_streams(tournament_id, session_factory)
            if current.board is None:
                return

    return StreamingResponse(handwritten_sse_frames(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _my_matches(db: Session, tournament: Tournament, athlete_ids) -> list[ScheduledMatchRead]:
    matches = live_board.load_matches(
        db,
        select(Match)
        .join(Bracket)
        .where(
            Bracket.tournament_id == tournament.id,
            Match.status != MatchStatus.BYE,
            or_(Match.athlete_red_id.in_(athlete_ids), Match.athlete_blue_id.in_(athlete_ids)),
        )
        .order_by(Match.area_id.is_(None), Match.area_id, Match.queue_position, Match.round_number, Match.id),
    )
    return live_board.scheduled_match_reads(db, tournament, matches)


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
    tournament = get_visible_tournament_or_404(db, tournament_id, is_admin)
    get_athlete_or_404(db, athlete_id)
    return _my_matches(db, tournament, [athlete_id])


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
    tournament = get_visible_tournament_or_404(db, tournament_id, is_admin)
    get_club_or_404(db, club_id)
    club_athletes = select(Athlete.id).where(Athlete.club_id == club_id)
    return _my_matches(db, tournament, club_athletes)
