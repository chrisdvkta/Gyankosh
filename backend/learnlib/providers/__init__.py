"""Model servers. To add one, write a module with a ChatModel and an Embedder and list it in `_PROVIDERS`."""

from __future__ import annotations

from learnlib.config import ChatConfig, EmbeddingConfig
from learnlib.providers import ollama, openai_compatible
from learnlib.providers.base import ChatModel, Embedder

_PROVIDERS = {
    "ollama": (ollama.OllamaChat, ollama.OllamaEmbedder),
    "openai": (openai_compatible.OpenAIChat, openai_compatible.OpenAIEmbedder),
}


def _lookup(name: str) -> tuple[type[ChatModel], type[Embedder]]:
    try:
        return _PROVIDERS[name]
    except KeyError:
        raise ValueError(f"unknown provider {name!r}; available: {', '.join(_PROVIDERS)}") from None


def make_chat(config: ChatConfig) -> ChatModel:
    return _lookup(config.provider)[0](config)


def make_embedder(config: EmbeddingConfig) -> Embedder:
    return _lookup(config.provider)[1](config)
