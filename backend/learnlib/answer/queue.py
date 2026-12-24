"""Limits how many texts are generated at once: on a small computer, two at a time are slower than in turn."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from learnlib.errors import Busy


class GenerationQueue:
    def __init__(self, concurrency: int, max_waiting: int):
        self._slots = asyncio.Semaphore(concurrency)
        self._limit = concurrency + max_waiting
        self._inside = 0

    def reserve(self) -> Reservation:
        """Take a place in the line, or raise Busy at once. Give it back with `release`."""
        if self._inside >= self._limit:
            raise Busy("Many questions are being answered right now. Please try again in a moment.")
        self._inside += 1
        return Reservation(self)

    @asynccontextmanager
    async def turn(self) -> AsyncIterator[None]:
        reservation = self.reserve()
        try:
            async with reservation.turn():
                yield
        finally:
            reservation.release()


class Reservation:
    def __init__(self, queue: GenerationQueue):
        self._queue = queue
        self._held = True

    @asynccontextmanager
    async def turn(self) -> AsyncIterator[None]:
        async with self._queue._slots:
            yield

    def release(self) -> None:
        if self._held:
            self._held = False
            self._queue._inside -= 1
