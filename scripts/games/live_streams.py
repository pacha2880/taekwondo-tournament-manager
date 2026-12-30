import json
import math
from types import SimpleNamespace

import anyio

from app.services import live_stream

PING = ": ping"


def message_in(frame):
    text = frame.strip()
    if not text.startswith("event: "):
        return text
    name, data = text.split("\n", 1)
    return {"event": name.removeprefix("event: "), "data": json.loads(data.removeprefix("data: "))}


def messages_in(text):
    return [message_in(frame) for frame in text.split("\n\n") if frame.strip()]


class StreamWithoutRealTime:
    def __init__(self, moments, send):
        self.moments = [dict(moment) for moment in moments]
        self.send = send
        self.now = 0.0
        self.current = 0
        self.received = [[] for _ in moments]
        self.closed_by_the_server = True

    def __enter__(self):
        self.real = {name: getattr(live_stream, name) for name in ("time", "sse_frames", "_wait_for_change")}
        real_frames = self.real["sse_frames"]

        async def frames_with_their_moment(*arguments):
            async for frame in real_frames(*arguments):
                self.received[self.current].append(message_in(frame.decode()))
                yield frame

        live_stream.time = SimpleNamespace(monotonic=lambda: self.now)
        live_stream.sse_frames = frames_with_their_moment
        live_stream._wait_for_change = self.wait_for_change
        return self

    def __exit__(self, *_):
        for name, value in self.real.items():
            setattr(live_stream, name, value)

    def stop_watching(self):
        self.closed_by_the_server = False
        self.now = math.inf

    async def wait_for_change(self, seen_version, timeout):
        wait_ends = self.now + timeout
        while self.now < wait_ends and live_stream.live_board.current_version() == seen_version:
            moment = self.moments[self.current]
            if "after" in moment:
                await anyio.to_thread.run_sync(self.send, moment.pop("after"))
            elif moment.get("seconds"):
                step = min(moment["seconds"], wait_ends - self.now)
                moment["seconds"] -= step
                self.now += step
            elif self.current + 1 < len(self.moments):
                self.current += 1
            else:
                return self.stop_watching()
