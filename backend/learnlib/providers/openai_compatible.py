"""Any server with the OpenAI HTTP API: llama.cpp, LM Studio, vLLM, or a hosted service."""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator, Sequence

import httpx

from learnlib.errors import ModelUnavailable
from learnlib.providers.base import ChatModel, ChatStats, Embedder, Message, ServerClient


class _OpenAI(ServerClient):
    """`base_url` includes the version, e.g. http://127.0.0.1:8080/v1"""

    async def installed_models(self) -> list[str] | None:
        try:
            response = await self.http.get("/models", timeout=5)
        except httpx.HTTPError as error:
            raise self.unreachable(error) from error
        if response.status_code != 200:
            return None  # listing models is optional in this API
        try:
            return [m["id"] for m in response.json()["data"]]
        except (ValueError, KeyError, TypeError):
            return None


class OpenAIChat(_OpenAI, ChatModel):
    async def stream(self, messages: Sequence[Message], max_tokens: int, stats: ChatStats) -> AsyncGenerator[str]:
        body = {
            "model": self.model,
            "messages": list(messages),
            "stream": True,
            "stream_options": {"include_usage": True},
            "temperature": self.config.temperature,
            "max_tokens": max_tokens,
            **self.config.options,
        }
        finished = False
        try:
            async with self.http.stream("POST", "/chat/completions", json=body) as response:
                if response.status_code != 200:
                    raise self.rejected(response.status_code, self.model)
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        finished = True
                        break
                    event = json.loads(data)
                    if event.get("error"):
                        raise ModelUnavailable(f"The model {self.model} stopped with an error. See its server's log.")
                    if usage := event.get("usage"):
                        stats["prompt_tokens"] = usage.get("prompt_tokens") or 0
                        stats["answer_tokens"] = usage.get("completion_tokens") or 0
                    for choice in event.get("choices") or []:
                        if text := (choice.get("delta") or {}).get("content"):
                            yield text
                        if reason := choice.get("finish_reason"):
                            finished = True
                            stats["truncated"] = reason == "length"
        except (httpx.HTTPError, ValueError) as error:
            raise self.unreachable(error) from error
        if not finished:
            raise ModelUnavailable(f"The model {self.model} stopped before finishing.")


class OpenAIEmbedder(_OpenAI, Embedder):
    async def _embed(self, texts: list[str]) -> list[list[float]]:
        body = {"model": self.model, "input": texts, **self.config.options}
        try:
            response = await self.http.post("/embeddings", json=body)
            if response.status_code != 200:
                raise self.rejected(response.status_code, self.model)
            rows = sorted(response.json()["data"], key=lambda row: row["index"])
            return [row["embedding"] for row in rows]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            raise self.unreachable(error) from error
