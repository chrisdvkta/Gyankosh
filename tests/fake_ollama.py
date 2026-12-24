"""A stand-in for the model server: fast, repeatable, and able to misbehave."""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import numpy as np

from learnlib.library import Library
from learnlib.retrieval.search import query_terms
from learnlib.text import keywords

# Words that mean the same, so that the fake can find Nepali text for an English question and the reverse.
CONCEPTS = [
    {"photosynthesis", "प्रकाश", "संश्लेषण"},
    {"water", "पानी"},
    {"river", "नदी"},
    {"plant", "बिरुवा"},
    {"nepal", "नेपाल"},
]
_CONCEPT_OF = {k: str(n) for n, group in enumerate(CONCEPTS) for word in group for k in keywords(word, ("en", "ne"))}
DIMENSIONS = 256


def fake_vector(text: str, dimensions: int = DIMENSIONS) -> list[float]:
    text = text.split("| query: ")[-1].split("| text: ")[-1]
    vector = np.zeros(dimensions)
    for word in query_terms(text, ("en", "ne")):
        word = _CONCEPT_OF.get(word, word)
        seed = int.from_bytes(hashlib.sha256(word.encode()).digest()[:8])
        vector += np.random.default_rng(seed).normal(size=dimensions)
    if not vector.any():
        vector[0] = 1.0
    return vector.tolist()


class FakeOllama:
    def __init__(self) -> None:
        self.models = ["test-chat:latest", "test-embed:latest"]
        self.dimensions = DIMENSIONS
        self.answer: str | Callable[[list[dict[str, str]]], str] = "Plants make food from light [1]."
        self.chats: list[dict[str, Any]] = []
        self.embedded: list[str] = []
        self.down = False
        self.break_after: int | None = None  # pieces, then the connection is lost
        self.done_reason = "stop"
        self.before_answer: Callable[[], Any] | None = None
        self.pause = 0.0  # seconds between pieces
        self.stopped_early = 0

    def attach(self, library: Library) -> None:
        for server in (library.chat, library.embedder):
            server.http = httpx.AsyncClient(transport=httpx.MockTransport(self.handle), base_url=server.config.base_url)

    async def handle(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("refused")
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": m} for m in self.models]})
        body = json.loads(request.content)
        if body["model"] not in self.models:
            return httpx.Response(404, json={"error": "model not found"})
        if request.url.path == "/api/embed":
            self.embedded.extend(body["input"])
            return httpx.Response(200, json={"embeddings": [fake_vector(t, self.dimensions) for t in body["input"]]})
        assert request.url.path == "/api/chat"
        self.chats.append(body)
        answer = self.answer(body["messages"]) if callable(self.answer) else self.answer
        return httpx.Response(200, stream=_Stream(self, answer))


class _Stream(httpx.AsyncByteStream):
    def __init__(self, server: FakeOllama, answer: str):
        self.server = server
        self.answer = answer
        self.finished = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        if self.server.before_answer is not None:
            await self.server.before_answer()
        pieces = [self.answer[i : i + 5] for i in range(0, len(self.answer), 5)]
        for number, piece in enumerate(pieces):
            if self.server.break_after == number:
                raise httpx.ReadError("connection lost")
            yield json.dumps({"message": {"content": piece}, "done": False}).encode() + b"\n"
            await asyncio.sleep(self.server.pause)
        self.finished = True
        yield json.dumps({"done": True, "done_reason": self.server.done_reason, "eval_count": 5}).encode() + b"\n"

    async def aclose(self) -> None:
        if not self.finished:
            self.server.stopped_early += 1
