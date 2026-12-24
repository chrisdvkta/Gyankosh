"""Configuration: `config.yaml`, overridden by `LEARNLIB_*` environment variables."""

from __future__ import annotations

import ipaddress
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, SecretStr, field_validator, model_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AppConfig(Section):
    name: str = "Learning Library"


class ServerConfig(Section):
    host: str = "127.0.0.1"
    port: int = Field(8000, ge=1, le=65535)
    admin_token: SecretStr | None = None
    # Host names this server answers to, without the port. Empty: loopback names, and when bound to another address
    # also this computer's own names and every IP address.
    allowed_hosts: list[str] = []
    # Other web origins that may call the API, e.g. a separately hosted interface.
    cors_origins: list[str] = []
    static_dir: Path = Path("frontend/out")

    @field_validator("admin_token")
    @classmethod
    def _token_is_usable(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None or not value.get_secret_value().strip():
            return None
        if len(value.get_secret_value()) < 8:
            raise ValueError("the admin token needs at least 8 characters")
        return value

    @property
    def is_loopback(self) -> bool:
        return is_loopback(self.host)


class DatabaseConfig(Section):
    url: str = "postgresql://learnlib:learnlib@127.0.0.1:5432/learnlib"
    pool_size: int = Field(5, ge=1, le=50)

    @property
    def async_url(self) -> str:
        scheme, sep, rest = self.url.partition("://")
        if not sep or scheme.split("+")[0] not in {"postgresql", "postgres"}:
            raise ValueError("database.url must start with postgresql://")
        return f"postgresql+asyncpg://{rest}"


class ModelConfig(Section):
    provider: str = "ollama"
    base_url: str = "http://127.0.0.1:11434"
    model: str
    api_key: SecretStr | None = None
    timeout_seconds: float = Field(600, gt=0)
    keep_alive: str | int = "10m"
    # Passed to the provider as they are, e.g. {num_thread: 4} or {num_gpu: 0} for Ollama.
    options: dict[str, Any] = {}


class ChatConfig(ModelConfig):
    model: str = "gemma4:e2b-it-qat"
    temperature: float = Field(0.1, ge=0, le=2)
    context_tokens: int = Field(4096, ge=1024)
    max_answer_tokens: int = Field(400, ge=32)
    max_summary_tokens: int = Field(500, ge=32)
    # Answers generated at the same time, and how many more may wait before "busy" is returned.
    concurrency: int = Field(1, ge=1)
    max_waiting: int = Field(8, ge=0)

    @model_validator(mode="after")
    def _leaves_room_for_sources(self) -> ChatConfig:
        if max(self.max_answer_tokens, self.max_summary_tokens) > self.context_tokens // 2:
            raise ValueError("answers and summaries may use at most half of context_tokens")
        return self


class EmbeddingConfig(ModelConfig):
    model: str = "embeddinggemma:300m-qat-q8_0"
    dimensions: int | None = Field(None, ge=8, le=4000)
    query_template: str = "{text}"
    document_template: str = "{text}"
    batch_size: int = Field(16, ge=1, le=256)

    @field_validator("query_template", "document_template")
    @classmethod
    def _has_text(cls, value: str) -> str:
        if "{text}" not in value:
            raise ValueError("the template must contain {text}")
        return value


class IngestConfig(Section):
    chunk_tokens: int = Field(220, ge=40, le=2000)
    overlap_tokens: int = Field(40, ge=0)
    max_file_mb: int = Field(50, ge=1)
    max_files: int = Field(20, ge=1)
    parse_timeout_seconds: float = Field(300, gt=0)
    parse_memory_mb: int = Field(1500, ge=256)
    temp_dir: Path = Path("data/tmp")
    # Fonts typed with the Preeti keyboard layout, converted to Unicode. Compared without case or spaces.
    preeti_fonts: list[str] = ["preeti"]
    # Fonts with other pre-Unicode layouts. Text set in them is refused rather than indexed as garbage.
    legacy_fonts: list[str] = [
        "kantipur", "sagarmatha", "himalb", "himali", "pcsnepali", "fontasy", "ganess", "navjeevan", "aakriti",
        "shangrila", "jagadamba", "krutidev", "devlys",
    ]  # fmt: skip

    @model_validator(mode="after")
    def _overlap_is_smaller(self) -> IngestConfig:
        if self.overlap_tokens * 2 > self.chunk_tokens:
            raise ValueError("overlap_tokens may be at most half of chunk_tokens")
        return self


class RetrievalConfig(Section):
    min_similarity: float = Field(0.30, ge=-1, le=1)
    # Excerpts given to the model.
    excerpts: int = Field(4, ge=1, le=20)
    # Excerpts one document may supply while other relevant documents are available.
    max_per_document: int = Field(2, ge=1)
    # 1 = relevance only, lower = more variety between excerpts.
    mmr_lambda: float = Field(0.7, ge=0, le=1)
    candidates: int = Field(40, ge=5, le=500)
    rrf_k: int = Field(60, ge=1)
    max_search_results: int = Field(100, ge=10, le=500)
    history_turns: int = Field(2, ge=0, le=10)


class TopicsConfig(Section):
    max_topics: int = Field(12, ge=1, le=50)
    min_documents: int = Field(3, ge=2)
    keywords: int = Field(6, ge=1, le=20)


class CollectionConfig(Section):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    language: str | None = None
    folder: Path | None = None


def config_file() -> Path:
    explicit = os.environ.get("LEARNLIB_CONFIG")
    if explicit:
        path = Path(explicit).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"LEARNLIB_CONFIG points to a file that does not exist: {path}")
        return path
    here = Path.cwd() / "config.yaml"
    return here if here.is_file() else REPO_ROOT / "config.yaml"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LEARNLIB_", env_nested_delimiter="__", extra="forbid")

    app: AppConfig = AppConfig()
    languages: list[str] = Field(["en", "ne"], min_length=1)
    server: ServerConfig = ServerConfig()
    database: DatabaseConfig = DatabaseConfig()
    chat: ChatConfig = ChatConfig()
    embedding: EmbeddingConfig = EmbeddingConfig()
    ingest: IngestConfig = IngestConfig()
    retrieval: RetrievalConfig = RetrievalConfig()
    topics: TopicsConfig = TopicsConfig()
    # Which sources are switched on, each with its own settings.
    sources: dict[str, dict[str, Any] | None] = {"folder": {}, "arxiv": {}}
    collections: list[CollectionConfig] = []

    _base_dir: Path = PrivateAttr(default=REPO_ROOT)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        path = config_file()
        yaml_source = YamlConfigSettingsSource(settings_cls, yaml_file=path, yaml_file_encoding="utf-8")
        return init_settings, env_settings, yaml_source

    def model_post_init(self, _context: Any) -> None:
        self._base_dir = config_file().parent

    def resolve(self, path: Path) -> Path:
        path = path.expanduser()
        return path if path.is_absolute() else self._base_dir / path


def is_loopback(host: str) -> bool:
    if host.lower() == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return False
    mapped = getattr(address, "ipv4_mapped", None)
    return (mapped or address).is_loopback


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
