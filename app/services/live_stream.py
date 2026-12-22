import asyncio
import time
from collections.abc import AsyncIterator, Callable

import anyio
from sqlalchemy.orm import Session

from app.models import Tournament, TournamentStatus
from app.services import live_board
from app.services.access import not_found
from app.services.live_board import Snapshot

CHANGE_CHECK_SECONDS = 0.2
_RENDER_CUTS_ANY_RESPONSE_AT_SECONDS = 100 * 60
STREAM_MAX_SECONDS = 30 * 60
assert STREAM_MAX_SECONDS < _RENDER_CUTS_ANY_RESPONSE_AT_SECONDS
RECONNECT_MILLISECONDS = 3000
PING_SECONDS = 15

SessionFactory = Callable[[], Session]

_snapshot_builds_in_flight: dict[int, asyncio.Future] = {}


async def _snapshot_shared_by_concurrent_streams(tournament_id: int, session_factory: SessionFactory) -> Snapshot:
    if live_board.is_fresh(tournament_id):
        return live_board.get_snapshot(tournament_id, session_factory)
    build = _snapshot_builds_in_flight.get(tournament_id)
    if build is None:
        build = asyncio.ensure_future(anyio.to_thread.run_sync(live_board.get_snapshot, tournament_id, session_factory))
        _snapshot_builds_in_flight[tournament_id] = build
        build.add_done_callback(lambda _: _snapshot_builds_in_flight.pop(tournament_id, None))
    return await asyncio.shield(build)


async def visible_snapshot_or_404(tournament_id: int, is_admin: bool, session_factory: SessionFactory) -> Snapshot:
    snapshot = await _snapshot_shared_by_concurrent_streams(tournament_id, session_factory)
    board = snapshot.board
    if board is None or (board.status == TournamentStatus.DRAFT and not is_admin):
        raise not_found(Tournament)
    return snapshot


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


async def sse_frames(tournament_id: int, first: Snapshot, session_factory: SessionFactory) -> AsyncIterator[bytes]:
    deadline = time.monotonic() + STREAM_MAX_SECONDS
    previous, current = None, first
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
