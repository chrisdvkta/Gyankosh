"""Ollama (https://ollama.com), through its native API."""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator, Sequence

import httpx

from learnlib.errors import ModelUnavailable
from learnlib.providers.base import ChatModel, ChatStats, Embedder, Message, ServerClient


class _Ollama(ServerClient):
    async def installed_models(self) -> list[str] | None:
        try:
            response = await self.http.get("/api/tags", timeout=5)
            response.raise_for_status()
            return [m["name"] for m in response.json()["models"]]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            raise self.unreachable(error) from error

    def is_installed(self, names: list[str]) -> bool:
        wanted = self.model if ":" in self.model.rsplit("/", 1)[-1] else f"{self.model}:latest"
        return wanted in names


class OllamaChat(_Ollama, ChatModel):
    async def stream(self, messages: Sequence[Message], max_tokens: int, stats: ChatStats) -> AsyncGenerator[str]:
        body = {
            "model": self.model,
            "messages": list(messages),
            "stream": True,
            "think": False,  # a small model would spend most of its budget thinking, unseen by the reader
            "keep_alive": self.config.keep_alive,
            "options": {
                "temperature": self.config.temperature,
                "num_ctx": self.config.context_tokens,
                "num_predict": max_tokens,
                **self.config.options,
            },
        }
        try:
            async with self.http.stream("POST", "/api/chat", json=body) as response:
                if response.status_code != 200:
                    raise self.rejected(response.status_code, self.model)
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    event = json.loads(line)
                    if event.get("error"):
                        raise ModelUnavailable(f"The model {self.model} stopped with an error. See the Ollama log.")
                    if text := (event.get("message") or {}).get("content"):
                        yield text
                    if event.get("done"):
                        stats["prompt_tokens"] = event.get("prompt_eval_count") or 0
                        stats["answer_tokens"] = event.get("eval_count") or 0
                        stats["truncated"] = event.get("done_reason") == "length"
                        return
        except (httpx.HTTPError, ValueError) as error:
            raise self.unreachable(error) from error
        raise ModelUnavailable(f"The model {self.model} stopped before finishing. It may have run out of memory.")


class OllamaEmbedder(_Ollama, Embedder):
    async def _embed(self, texts: list[str]) -> list[list[float]]:
        body = {
            "model": self.model,
            "input": texts,
            "keep_alive": self.config.keep_alive,
            "options": self.config.options,
        }
        try:
            response = await self.http.post("/api/embed", json=body)
            if response.status_code != 200:
                raise self.rejected(response.status_code, self.model)
            return response.json()["embeddings"]
        except (httpx.HTTPError, ValueError, KeyError) as error:
            raise self.unreachable(error) from error
