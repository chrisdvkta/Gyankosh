"""Everything the API and the command line share: settings, database, models and sources."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from learnlib import languages, text
from learnlib.answer.queue import GenerationQueue
from learnlib.config import Settings
from learnlib.db.models import Chunk
from learnlib.db.session import Database
from learnlib.errors import Conflict
from learnlib.parsers import parse_file
from learnlib.providers import make_chat, make_embedder
from learnlib.sources import load_sources
from learnlib.sources.base import SourceContext

REINDEX_MESSAGE = (
    "The library was indexed with another embedding model or settings. "
    "Run `learnlib reindex`, or restore the previous settings."
)


class Library:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.languages = tuple(languages.load(code).code for code in settings.languages)
        for collection in settings.collections:
            if collection.language is not None and collection.language not in self.languages:
                raise ValueError(f"collection {collection.name!r}: unknown language {collection.language!r}")
        self.db = Database(settings.database)
        self.chat = make_chat(settings.chat)
        self.embedder = make_embedder(settings.embedding)
        self.sources = load_sources(settings.sources)
        self.generation = GenerationQueue(settings.chat.concurrency, settings.chat.max_waiting)

    @property
    def index_key(self) -> str:
        return f"{self.embedder.key}|{text.analyzer_key(self.languages)}"

    @property
    def max_file_bytes(self) -> int:
        return self.settings.ingest.max_file_mb * 1024 * 1024

    def source_context(self) -> SourceContext:
        temp_dir = self.settings.resolve(self.settings.ingest.temp_dir)
        temp_dir.mkdir(parents=True, exist_ok=True)
        ingest = self.settings.ingest

        async def parse(path: Any, suffix: str) -> Any:
            return await parse_file(path, suffix, ingest)

        return SourceContext(parse=parse, temp_dir=temp_dir, max_file_bytes=self.max_file_bytes)

    async def index_is_current(self, session: AsyncSession) -> bool:
        """False if any stored excerpt was made with other settings. Cheap: both ends come from an index."""
        low, high = (await session.execute(select(func.min(Chunk.index_key), func.max(Chunk.index_key)))).one()
        return low is None or low == high == self.index_key

    async def require_current_index(self, session: AsyncSession) -> None:
        if not await self.index_is_current(session):
            raise Conflict(REINDEX_MESSAGE)

    async def close(self) -> None:
        await self.chat.close()
        await self.embedder.close()
        await self.db.close()
