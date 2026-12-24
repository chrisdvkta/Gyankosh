"""Server-sent events for an answer that may take a while to begin."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator, Callable
from contextlib import aclosing
from typing import Any

from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

KEEP_ALIVE_SECONDS = 10.0

Events = AsyncGenerator[tuple[str, dict[str, Any]]]


class EventStream(StreamingResponse):
    media_type = "text/event-stream"

    def __init__(self, events: Events, on_close: Callable[[], None]):
        super().__init__(_encode(events), headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
        self._on_close = on_close

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Not in the generator's own `finally`: that never runs if the reader leaves before the first event.
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._on_close()


async def _encode(events: Events) -> AsyncGenerator[bytes]:
    """Comments keep the connection open, and reveal a closed one, while the model is still reading."""
    queue: asyncio.Queue[tuple[str, dict[str, Any]] | None] = asyncio.Queue()

    async def pump() -> None:
        try:
            async with aclosing(events) as stream:
                async for event in stream:
                    queue.put_nowait(event)
        finally:
            queue.put_nowait(None)

    task = asyncio.create_task(pump())
    try:
        while True:
            try:
                async with asyncio.timeout(KEEP_ALIVE_SECONDS):
                    event = await queue.get()
            except TimeoutError:
                yield b": still working\n\n"
                continue
            if event is None:
                return
            name, data = event
            yield f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode()
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
