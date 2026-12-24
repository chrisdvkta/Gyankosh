"""What the rest of the program expects from a model server."""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator, Sequence
from typing import Literal, NotRequired, TypedDict

import httpx
import numpy as np

from learnlib.config import ChatConfig, EmbeddingConfig, ModelConfig
from learnlib.errors import ModelUnavailable


class Message(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatStats(TypedDict):
    """Filled in by `ChatModel.stream` when it ends. All optional: servers differ in what they report."""

    prompt_tokens: NotRequired[int]
    answer_tokens: NotRequired[int]
    truncated: NotRequired[bool]


class ServerClient:
    """The HTTP side shared by all providers: one connection pool and one way to report failures."""

    def __init__(self, config: ModelConfig):
        self.config = config
        self.model = config.model
        headers = {}
        if config.api_key is not None:
            headers["Authorization"] = f"Bearer {config.api_key.get_secret_value()}"
        # Proxy variables are ignored on purpose: the model server is local, and a school proxy would break it.
        self.http = httpx.AsyncClient(
            base_url=config.base_url.rstrip("/"),
            headers=headers,
            timeout=httpx.Timeout(config.timeout_seconds, connect=5),
            trust_env=False,
        )

    def unreachable(self, error: Exception) -> ModelUnavailable:
        if isinstance(error, httpx.TimeoutException) and not isinstance(error, httpx.ConnectTimeout):
            return ModelUnavailable("The model took too long to answer. Try again, or choose a smaller model.")
        return ModelUnavailable("The model server is not answering. Check that it is running.")

    @staticmethod
    def rejected(status: int, model: str) -> ModelUnavailable:
        if status == 404:
            return ModelUnavailable(f"The model {model} is not installed on the model server.")
        return ModelUnavailable(f"The model server could not run {model} (error {status}). See its log.")

    async def close(self) -> None:
        await self.http.aclose()


class ChatModel(ServerClient, ABC):
    config: ChatConfig

    @abstractmethod
    def stream(self, messages: Sequence[Message], max_tokens: int, stats: ChatStats) -> AsyncGenerator[str]:
        """Yield pieces of the answer. Closing the iterator must stop the generation."""

    @abstractmethod
    async def installed_models(self) -> list[str] | None:
        """Names the server offers, None if it does not say. Raises ModelUnavailable if it does not answer."""

    def is_installed(self, names: list[str]) -> bool:
        return self.model in names


class Embedder(ServerClient, ABC):
    config: EmbeddingConfig

    @abstractmethod
    async def _embed(self, texts: list[str]) -> list[list[float]]: ...

    @abstractmethod
    async def installed_models(self) -> list[str] | None: ...

    is_installed = ChatModel.is_installed

    @property
    def key(self) -> str:
        """Identifies the vector space. Vectors made under different keys must never be compared."""
        c = self.config
        templates = hashlib.sha256(f"{c.query_template}\0{c.document_template}".encode()).hexdigest()[:8]
        return f"{c.model}|{c.dimensions or 'full'}|{templates}"

    async def embed_query(self, text: str) -> np.ndarray:
        return (await self.embed([self.config.query_template.replace("{text}", text)]))[0]

    async def embed_documents(self, items: Sequence[tuple[str, str]]) -> np.ndarray:
        """`items` are (title, text) pairs."""
        template = self.config.document_template
        # Split on {text} first, so that a title or text containing "{text}" or "{title}" is left alone.
        before, _, after = template.partition("{text}")
        return await self.embed([before.replace("{title}", title or "none") + text + after for title, text in items])

    async def embed(self, texts: list[str]) -> np.ndarray:
        """Unit-length vectors, one row per text."""
        rows: list[np.ndarray] = []
        for start in range(0, len(texts), self.config.batch_size):
            batch = texts[start : start + self.config.batch_size]
            vectors = np.asarray(await self._embed(batch), dtype=np.float32)
            if vectors.ndim != 2 or vectors.shape[0] != len(batch) or vectors.shape[1] == 0:
                raise ModelUnavailable(f"The embedding model {self.model} returned an unexpected result.")
            wanted = self.config.dimensions
            if wanted is not None:
                if vectors.shape[1] < wanted:
                    raise ModelUnavailable(
                        f"{self.model} makes vectors of {vectors.shape[1]} numbers, fewer than the {wanted} configured."
                    )
                vectors = vectors[:, :wanted]
            lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
            if not np.isfinite(vectors).all() or not (lengths > 0).all():
                raise ModelUnavailable(f"The embedding model {self.model} returned an unusable vector.")
            rows.append(vectors / lengths)
        return np.concatenate(rows) if rows else np.empty((0, 0), dtype=np.float32)
