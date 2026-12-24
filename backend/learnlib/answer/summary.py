"""Summaries of whole documents, stored after the first time."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from learnlib import languages
from learnlib.answer import prompts
from learnlib.db.models import Chunk, Document, Summary
from learnlib.errors import ModelUnavailable, NotFound
from learnlib.library import Library
from learnlib.providers.base import ChatStats
from learnlib.text import estimate_tokens


async def summarize(library: Library, document_id: UUID, language: str | None, refresh: bool) -> dict[str, Any]:
    async with library.db.session() as session:
        document = await session.get(Document, document_id)
        if document is None:
            raise NotFound("This document does not exist any more.")
    code = language or document.language or library.languages[0]
    if code not in library.languages:  # stored when another language was configured
        code = library.languages[0]
    if not refresh and (stored := await _stored(library, document, code)):
        return stored
    async with library.generation.turn():
        # Somebody else may have asked for the same summary while this request waited.
        if not refresh and (stored := await _stored(library, document, code)):
            return stored
        return await _make(library, document, code)


async def _stored(library: Library, document: Document, code: str) -> dict[str, Any] | None:
    async with library.db.session() as session:
        found = await session.get(Summary, (document.id, code))
    if found is None:
        return None
    return {"summary": found.text, "language": code, "cached": True, "partial": found.partial}


async def _make(library: Library, document: Document, code: str) -> dict[str, Any]:
    config = library.settings.chat
    async with library.db.session() as session:
        rows = await session.scalars(
            select(Chunk.content).where(Chunk.document_id == document.id).order_by(Chunk.ordinal)
        )
        excerpts = list(rows)
    if not excerpts:
        raise NotFound("This document does not exist any more.")
    budget = config.context_tokens - config.max_summary_tokens - 400
    chosen = spread_evenly(excerpts, budget)
    language = languages.load(code)
    messages = prompts.summary_messages(
        document.title, "\n\n".join(chosen), language, words=max(60, config.max_summary_tokens // 4)
    )
    stats: ChatStats = {}
    text = "".join([piece async for piece in library.chat.stream(messages, config.max_summary_tokens, stats)]).strip()
    if not text:
        raise ModelUnavailable("The model returned an empty summary. Try again.")
    if stats.get("truncated"):
        text += " …"
    partial = len(chosen) < len(excerpts)
    values = {"text": text, "partial": partial, "model": library.chat.model}
    try:
        async with library.db.session.begin() as session:
            # Not stored if the document changed while the model was reading the old version.
            current = await session.scalar(
                select(Document.fingerprint).where(Document.id == document.id).with_for_update()
            )
            if current == document.fingerprint:
                await session.execute(
                    insert(Summary)
                    .values(document_id=document.id, language=code, **values)
                    .on_conflict_do_update(
                        index_elements=[Summary.document_id, Summary.language],
                        set_={**values, "created_at": func.now()},
                    )
                )
    except IntegrityError:
        pass
    return {"summary": text, "language": code, "cached": False, "partial": partial}


def spread_evenly(excerpts: Sequence[str], budget: int) -> list[str]:
    """As many excerpts as fit, from the whole length of the document: the first pages alone would give a
    summary of the preface."""
    count = len(excerpts)
    while count > 1:
        chosen = [excerpts[i * len(excerpts) // count] for i in range(count)]
        needed = sum(map(estimate_tokens, chosen))
        if needed <= budget:
            return chosen
        count = min(count - 1, max(1, count * budget // needed))
    return [excerpts[0]]
