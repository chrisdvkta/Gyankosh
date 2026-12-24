"""Bring documents into the library: list, compare, parse, cut, embed, store.

Every document is stored in one transaction, so stopping at any moment leaves the library consistent, and
running again continues where it stopped.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePath
from typing import Any
from uuid import UUID

import numpy as np
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from learnlib import languages
from learnlib.db.models import Chunk, Collection, Document, Summary, as_array
from learnlib.errors import LibraryError, NotFound
from learnlib.ingest.chunking import Excerpt, cut
from learnlib.library import Library
from learnlib.parsers import PARSER_VERSION
from learnlib.parsers.base import ParsedFile, ParseError, UnreadableFont, plain_font_name
from learnlib.sources.base import Item
from learnlib.text import clean, keywords, truncate, tsvector_literal

log = logging.getLogger(__name__)

MAX_REPORTED = 200  # errors and warnings kept per job
_INCOMPLETE = "incomplete:"  # before the fingerprint of a document that has to be fetched again


@dataclass
class Progress:
    total: int = 0
    done: int = 0
    current: str | None = None
    added: int = 0
    updated: int = 0
    unchanged: int = 0
    removed: int = 0
    errors: list[dict[str, str]] = field(default_factory=list)
    warnings: list[dict[str, str]] = field(default_factory=list)
    on_change: Callable[[Progress], Awaitable[None]] | None = field(default=None, repr=False)

    async def report(self) -> None:
        if self.on_change is not None:
            await self.on_change(self)

    def error(self, item: str, message: str) -> None:
        if len(self.errors) < MAX_REPORTED:
            self.errors.append({"item": truncate(item, 200), "message": message})

    def warn(self, item: str, message: str) -> None:
        if len(self.warnings) < MAX_REPORTED:
            self.warnings.append({"item": truncate(item, 200), "message": message})

    @property
    def nothing_worked(self) -> bool:
        return bool(self.errors) and not (self.added or self.updated or self.unchanged or self.removed)


@dataclass(frozen=True)
class _Existing:
    id: UUID
    title: str
    source: str
    origin: str
    external_id: str
    content_hash: str
    fingerprint: str


async def ingest(
    library: Library,
    collection_id: UUID,
    source_id: str,
    items: Sequence[Item],
    progress: Progress,
    complete_origin: str | None = None,
) -> None:
    """Add or update `items`. With `complete_origin`, also remove what is no longer there."""
    async with library.db.session() as session:
        collection = await session.get(Collection, collection_id)
        if collection is None:
            raise NotFound("This collection does not exist any more.")
        await library.require_current_index(session)
    worker = _Worker(library, collection, source_id, items, progress)
    progress.total = len(items)
    await progress.report()
    for item in items:
        progress.current = truncate(item.label, 200)
        await progress.report()
        try:
            await worker.process(item)
        except ParseError as error:
            progress.error(item.label, str(error))
        except OSError as error:
            log.warning("cannot read %s: %s", item.label, error)
            progress.error(item.label, "The file could not be opened.")
        except LibraryError:
            raise  # e.g. the model server went away: every other file would fail as well
        except DBAPIError as error:
            if error.connection_invalidated:
                raise
            log.exception("could not store %s", item.label)
            progress.error(item.label, "The document could not be stored.")
        except Exception:
            log.exception("could not process %s", item.label)
            progress.error(item.label, "The document could not be processed.")
        progress.done += 1
        await progress.report()
    progress.current = None
    if complete_origin is not None:
        await worker.remove_missing(complete_origin)
    await progress.report()


class _Worker:
    def __init__(
        self, library: Library, collection: Collection, source_id: str, items: Sequence[Item], progress: Progress
    ):
        self.library = library
        self.collection = collection
        self.source_id = source_id
        self.progress = progress
        self.listed = {(item.origin, item.external_id) for item in items}
        self.index_key = library.index_key

    # ------------------------------------------------------------ one document

    async def process(self, item: Item) -> None:
        content_hash = await item.content_hash()
        fingerprint = self._fingerprint(content_hash)
        async with self.library.db.session() as session:
            existing = await self._find(session, item)
            if existing is None:
                twin = await self._find_twin(session, content_hash, item)
                if twin is not None and self._was_moved(twin, item):
                    await self._adopt(session, twin, item)
                    existing = twin
                elif twin is not None:
                    self.progress.unchanged += 1
                    self.progress.warn(item.label, f"The same file is already here as “{twin.title}”.")
                    return
        if existing is not None and existing.fingerprint == fingerprint:
            self.progress.unchanged += 1
            return

        try:
            parsed = await item.load()
        except UnreadableFont:
            if existing is not None:
                await self._remove_garbled(existing, content_hash)
            raise
        if parsed.incomplete:
            fingerprint = _INCOMPLETE + fingerprint
            if existing is not None and not existing.fingerprint.startswith(_INCOMPLETE):
                self.progress.unchanged += 1
                self.progress.warn(item.label, "The full text could not be fetched now. The stored copy was kept.")
                return
            if existing is not None and existing.fingerprint == fingerprint:
                self.progress.unchanged += 1
                for warning in parsed.warnings:
                    self.progress.warn(item.label, clean(warning))
                return
        excerpts = _unique(cut(parsed.blocks, self.library.settings.ingest.chunk_tokens,
                               self.library.settings.ingest.overlap_tokens))  # fmt: skip
        if not excerpts:
            raise ParseError("No usable text was found in this file.")
        title = self._title(item, parsed)
        vectors = await self.library.embedder.embed_documents(
            [(embed_title(title, e.heading), e.text) for e in excerpts]
        )
        values = self._document_values(item, parsed, excerpts, title, content_hash, fingerprint, vectors)
        async with self.library.db.session.begin() as session:
            document_id = await self._store_document(session, existing, values)
            await session.execute(insert(Chunk), self._chunk_values(document_id, excerpts, vectors))
            await touch(session, self.collection.id)
        for warning in values["warnings"]:
            self.progress.warn(item.label, warning)

    async def _store_document(self, session: AsyncSession, existing: _Existing | None, values: dict[str, Any]) -> UUID:
        if existing is not None:
            # The row may have been deleted while the file was being read; then it is added again.
            found = await session.scalar(select(Document.id).where(Document.id == existing.id).with_for_update())
            if found is not None:
                await session.execute(delete(Chunk).where(Chunk.document_id == found))
                await session.execute(delete(Summary).where(Summary.document_id == found))
                await session.execute(
                    update(Document).where(Document.id == found).values(**values, updated_at=func.now())
                )
                self.progress.updated += 1
                return found
        document_id = await session.scalar(insert(Document).values(**values).returning(Document.id))
        self.progress.added += 1
        return document_id

    def _document_values(
        self,
        item: Item,
        parsed: ParsedFile,
        excerpts: list[Excerpt],
        title: str,
        content_hash: str,
        fingerprint: str,
        vectors: np.ndarray,
    ) -> dict[str, Any]:
        body = " ".join(b.text for b in parsed.blocks if not b.heading) or excerpts[0].text
        text = clean(body[:5000])
        mean = vectors.mean(axis=0)
        length = float(np.linalg.norm(mean))
        return {
            "collection_id": self.collection.id,
            "title": title,
            "source": self.source_id,
            "origin": item.origin,
            "external_id": item.external_id,
            "filename": item.filename,
            "language": languages.detect(clean(body[:20_000]), self.library.languages, self.collection.language),
            "page_count": parsed.page_count,
            "chunk_count": len(excerpts),
            "excerpt": truncate(text, 300),
            "details": _clean_metadata({**parsed.metadata, **item.metadata}),
            "warnings": [clean(w) for w in parsed.warnings],
            "content_hash": content_hash,
            "fingerprint": fingerprint,
            "embedding": mean / length if length > 0 else None,
            "index_key": self.index_key,
        }

    def _chunk_values(self, document_id: UUID, excerpts: list[Excerpt], vectors: np.ndarray) -> list[dict[str, Any]]:
        return [
            {
                "document_id": document_id,
                "collection_id": self.collection.id,
                "ordinal": ordinal,
                "page": excerpt.page,
                "heading": excerpt.heading,
                "content": excerpt.text,
                "content_hash": _hash(excerpt.text),
                "terms": tsvector_literal(keywords(excerpt.text, self.library.languages)),
                "embedding": vector,
                "index_key": self.index_key,
            }
            for ordinal, (excerpt, vector) in enumerate(zip(excerpts, vectors, strict=True))
        ]

    def _fingerprint(self, content_hash: str) -> str:
        """Changes if the file or anything about how it is processed changes. The embedding is not part of it:
        `reindex` renews that without reading the files again."""
        ingest = self.library.settings.ingest
        fonts = [
            sorted({plain_font_name(f) for f in names} - {""}) for names in (ingest.preeti_fonts, ingest.legacy_fonts)
        ]
        parts = [content_hash, PARSER_VERSION, ingest.chunk_tokens, ingest.overlap_tokens, *fonts]
        return _hash(repr(parts))

    @staticmethod
    def _title(item: Item, parsed: ParsedFile) -> str:
        title = item.title or parsed.title
        if not title and item.filename:
            title = PurePath(item.filename).stem.replace("_", " ")
        return truncate(clean(title or item.label), 300) or item.label

    # ------------------------------------------------------------ finding and removing

    _COLUMNS = (
        Document.id, Document.title, Document.source, Document.origin, Document.external_id,
        Document.content_hash, Document.fingerprint,
    )  # fmt: skip

    async def _find(self, session: AsyncSession, item: Item) -> _Existing | None:
        row = (
            await session.execute(
                select(*self._COLUMNS).where(
                    Document.collection_id == self.collection.id,
                    Document.source == self.source_id,
                    Document.origin == item.origin,
                    Document.external_id == item.external_id,
                )
            )
        ).one_or_none()
        return _Existing(*row) if row else None

    async def _find_twin(self, session: AsyncSession, content_hash: str, item: Item) -> _Existing | None:
        rows = await session.execute(
            select(*self._COLUMNS)
            .where(Document.collection_id == self.collection.id, Document.content_hash == content_hash)
            .order_by(Document.created_at, Document.id)
        )
        twins = [_Existing(*row) for row in rows]
        return next((t for t in twins if self._was_moved(t, item)), twins[0] if twins else None)

    def _was_moved(self, twin: _Existing, item: Item) -> bool:
        """A folder file whose old path is gone was renamed or moved: keep the document and its bookmarks."""
        if twin.source == self.source_id == "upload":
            return twin.external_id == item.filename  # stored before uploads were told apart by content
        return (
            twin.source == self.source_id == "folder"
            and (twin.origin, twin.external_id) not in self.listed
            and not Path(twin.origin, twin.external_id).exists()  # it may be in a folder not being read now
        )

    @staticmethod
    async def _adopt(session: AsyncSession, twin: _Existing, item: Item) -> None:
        await session.execute(
            update(Document)
            .where(Document.id == twin.id)
            .values(origin=item.origin, external_id=item.external_id, filename=item.filename)
        )
        await session.commit()

    async def _remove_garbled(self, existing: _Existing, content_hash: str) -> None:
        """The file was refused for its font, so what was read from it under other settings is not text. If the file
        itself changed, and its earlier content was accepted under these settings, that content is kept."""
        accepted = existing.fingerprint == self._fingerprint(existing.content_hash)
        if accepted and existing.content_hash != content_hash:
            return
        async with self.library.db.session.begin() as session:
            removed = await session.scalar(delete(Document).where(Document.id == existing.id).returning(Document.id))
            if removed is None:
                return
            await touch(session, self.collection.id)
        self.progress.removed += 1

    async def remove_missing(self, origin: str) -> None:
        async with self.library.db.session.begin() as session:
            rows = await session.execute(
                select(Document.id, Document.external_id).where(
                    Document.collection_id == self.collection.id,
                    Document.source == self.source_id,
                    Document.origin == origin,
                )
            )
            gone = [row.id for row in rows if (origin, row.external_id) not in self.listed]
            if not gone:
                return
            if not self.listed:
                # More likely an unplugged disk than a wish to empty the library.
                self.progress.warn(
                    origin, f"The folder is empty, so its {len(gone)} stored documents were kept. Delete them by hand."
                )
                return
            await session.execute(delete(Document).where(Document.id.in_(gone)))
            await touch(session, self.collection.id)
        self.progress.removed += len(gone)


async def touch(session: AsyncSession, collection_id: UUID) -> None:
    await session.execute(
        update(Collection).where(Collection.id == collection_id).values(documents_changed_at=func.clock_timestamp())
    )


# ---------------------------------------------------------------- reindex


async def reindex(library: Library, progress: Progress, batch: int = 64) -> None:
    """Make vectors and keywords again with the current settings. Can be stopped and continued."""
    key = library.index_key
    async with library.db.session() as session:
        outdated = select(func.count()).select_from(Chunk).where(Chunk.index_key != key)
        progress.total = await session.scalar(outdated) or 0
    await progress.report()
    while True:
        async with library.db.session() as session:
            rows = (
                await session.execute(
                    select(Chunk.id, Chunk.content, Chunk.heading, Document.title)
                    .join(Document, Document.id == Chunk.document_id)
                    .where(Chunk.index_key != key)
                    .order_by(Chunk.id)
                    .limit(batch)
                )
            ).all()
        if not rows:
            break
        vectors = await library.embedder.embed_documents([(embed_title(r.title, r.heading), r.content) for r in rows])
        async with library.db.session.begin() as session:
            for row, vector in zip(rows, vectors, strict=True):
                await session.execute(
                    update(Chunk)
                    .where(Chunk.id == row.id)
                    .values(
                        embedding=vector,
                        terms=tsvector_literal(keywords(row.content, library.languages)),
                        index_key=key,
                    )
                )
        progress.done += len(rows)
        await progress.report()
    async with library.db.session.begin() as session:
        stale = (await session.scalars(select(Document.id).where(Document.index_key != key))).all()
        for document_id in stale:
            rows = await session.scalars(select(Chunk.embedding).where(Chunk.document_id == document_id))
            vectors = np.array([as_array(v) for v in rows])
            mean = vectors.mean(axis=0) if len(vectors) else None
            if mean is not None:
                mean = mean / (float(np.linalg.norm(mean)) or 1.0)
            await session.execute(
                update(Document).where(Document.id == document_id).values(embedding=mean, index_key=key)
            )
            progress.updated += 1
    await progress.report()


# ---------------------------------------------------------------- helpers


def embed_title(title: str, heading: str | None) -> str:
    return f"{title} — {heading}" if heading and heading != title else title


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _unique(excerpts: list[Excerpt]) -> list[Excerpt]:
    seen: set[str] = set()
    return [e for e in excerpts if not (e.text in seen or seen.add(e.text))]


def _clean_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    def tidy(value: Any) -> Any:
        if isinstance(value, str):
            return truncate(clean(value), 500)
        if isinstance(value, list):
            return [tidy(v) for v in value[:100]]
        return value

    return {key: tidied for key, value in metadata.items() if (tidied := tidy(value))}
