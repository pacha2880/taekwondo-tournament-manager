import asyncio
import logging
import time
from typing import NamedTuple

from app.services import live_board

FRESH_SECONDS = 1
FRESH_SECONDS_IF_NOTHING_CHANGED = 5
RENEWED_BEHIND_SECONDS = 5
SHOWN_IF_THE_RENEWAL_FAILS_SECONDS = 120
MOST_COPIES = 500
MOST_RENEWALS_AT_ONCE = 2
logger = logging.getLogger(__name__)


class Copy(NamedTuple):
    born: float
    version: int
    messages: list[dict]

    @property
    def age(self) -> float:
        return time.monotonic() - self.born

    @property
    def is_fresh(self) -> bool:
        return self.age < (FRESH_SECONDS_IF_NOTHING_CHANGED if self.version == live_board.current_version() else FRESH_SECONDS)


def _is_public_read(scope) -> bool:
    return (
        scope["type"] == "http" and scope["method"] == "GET" and scope["path"].startswith("/api/v1/") and "/live" not in scope["path"]
        and not any(name in (b"authorization", b"origin") for name, _ in scope["headers"])
    )


def public_reads_from_a_copy(app):
    copies: dict[tuple, Copy] = {}
    renewals: dict[tuple, asyncio.Task] = {}
    turns = asyncio.Semaphore(MOST_RENEWALS_AT_ONCE)

    async def renew(key, scope, receive) -> Copy:
        messages = []

        async def keep(message):
            messages.append(message)

        async with turns:
            born, version = time.monotonic(), live_board.current_version()
            try:
                await app(scope, receive, keep)
            except Exception:
                if not messages:
                    raise
                logger.exception("Falló la lectura pública %s", scope["path"])
        copy = Copy(born, version, messages)
        old = copies.get(key)
        if messages[0]["status"] == 200:
            if len(copies) >= MOST_COPIES:
                copies.clear()
            copies[key] = copy
        elif messages[0]["status"] >= 500 and old and old.age < SHOWN_IF_THE_RENEWAL_FAILS_SECONDS:
            return old
        else:
            copies.pop(key, None)
        return copy

    async def shared(scope, receive, send):
        if not _is_public_read(scope):
            return await app(scope, receive, send)
        key = scope["path"], scope["query_string"]
        if scope["path"].endswith(("/podiums", "/ranking")):
            asked_at = live_board.current_version()
            copy = copies.get(key)
            while copy is None or copy.version < asked_at or not copy.is_fresh:
                if key not in renewals:
                    renewals[key] = asyncio.ensure_future(renew(key, scope, receive))
                    renewals[key].add_done_callback(lambda _: renewals.pop(key))
                previous, copy = copy, await asyncio.shield(renewals[key])
                if copy is previous or copy.messages[0]["status"] != 200:
                    break
            for message in copy.messages:
                await send(message)
            return
        copy = copies.get(key)
        if copy is None or not copy.is_fresh:
            if key not in renewals:
                renewals[key] = asyncio.ensure_future(renew(key, scope, receive))
                renewals[key].add_done_callback(lambda _: renewals.pop(key))
            if copy is None or copy.age > RENEWED_BEHIND_SECONDS:
                copy = await asyncio.shield(renewals[key])
        for message in copy.messages:
            await send(message)

    return shared
