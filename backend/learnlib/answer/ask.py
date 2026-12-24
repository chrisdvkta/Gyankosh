"""Answer a question from the library, as a stream of events."""

from __future__ import annotations

import itertools
import logging
from collections.abc import AsyncGenerator, Sequence
from contextlib import aclosing
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import func, insert, select, update
from sqlalchemy.exc import DBAPIError

from learnlib import languages
from learnlib.answer import prompts
from learnlib.answer.queue import Reservation
from learnlib.db.models import ChatMessage, ChatSession
from learnlib.db.session import DB_ERRORS
from learnlib.errors import LibraryError
from learnlib.languages import Language
from learnlib.library import Library
from learnlib.providers.base import ChatStats
from learnlib.retrieval.fusion import Hit
from learnlib.retrieval.search import Scope, find_excerpts, is_empty
from learnlib.text import one_line, truncate

log = logging.getLogger(__name__)

Event = tuple[str, dict[str, Any]]


@dataclass(frozen=True)
class Question:
    text: str
    scope: Scope
    language: str | None = None
    profile_id: UUID | None = None
    session_id: UUID | None = None


async def ask(library: Library, question: Question, place: Reservation) -> AsyncGenerator[Event]:
    """Yields `sources`, then `token`s, then `done` or `error`. Never raises for expected failures."""
    try:
        async with aclosing(_answer(library, question, place)) as events:
            async for event in events:
                yield event
    except LibraryError as error:
        yield "error", {"message": error.message, "code": error.code}
    except DB_ERRORS:
        log.exception("database problem while answering")
        yield "error", {"message": "The database is not answering.", "code": "db_unavailable"}
    except Exception:
        log.exception("could not answer")
        yield "error", {"message": "Something went wrong while answering.", "code": "internal"}


async def _answer(library: Library, question: Question, place: Reservation) -> AsyncGenerator[Event]:
    codes = library.languages
    language = languages.load(question.language or languages.detect(question.text, codes) or codes[0])
    history = await _history(library, question.session_id)
    async with library.db.session() as session:
        await library.require_current_index(session)
        empty = await is_empty(session, question.scope)
        hits: list[Hit] = []
        if not empty:
            hits = await find_excerpts(library, session, question.text, question.scope)
            if not hits and history:
                # "And why is that?" means nothing alone: look again together with the question before it.
                hits = await find_excerpts(library, session, f"{history[-1][0]} {question.text}", question.scope)
    if not hits:
        yield "sources", {"sources": [], "distinct_documents": 0}
        yield await _finish(library, question, language, [], "empty_library" if empty else "no_match")
        return

    messages, hits = _fit(library, question.text, hits, language, history)
    sources = [
        {
            "n": n,
            "document_id": str(hit.document_id),
            "title": hit.title,
            "page": hit.page,
            "excerpt": hit.content,
            "score": round(min(1.0, max(0.0, hit.similarity)), 4),
        }
        for n, hit in enumerate(hits, start=1)
    ]
    yield "sources", {"sources": sources, "distinct_documents": len({h.document_id for h in hits})}

    parts: list[str] = []
    stats: ChatStats = {}
    gate = prompts.NotFoundFilter()
    async with place.turn():
        # `aclosing` stops the generation when nobody listens any more.
        async with aclosing(library.chat.stream(messages, library.settings.chat.max_answer_tokens, stats)) as stream:
            async for piece in stream:
                parts.append(piece)
                if shown := gate.push(piece):
                    yield "token", {"text": shown}
    if stats.get("prompt_tokens", 0) + stats.get("answer_tokens", 0) >= library.settings.chat.context_tokens:
        log.warning("the prompt filled the context window; lower retrieval.excerpts or raise chat.context_tokens")

    answer = "".join(parts).strip()
    if not answer or prompts.says_not_found(answer):
        yield await _finish(library, question, language, sources, "model")
        return
    answer, citations = prompts.check_citations(prompts.drop_signal(answer), len(sources))
    if stats.get("truncated"):
        answer += " …"
    yield await _finish(library, question, language, sources, None, answer, citations)


def _fit(
    library: Library, question: str, hits: list[Hit], language: Language, history: Sequence[tuple[str, str]]
) -> tuple[list[Any], list[Hit]]:
    """Drop the oldest history, then the last sources, until the prompt fits. A server that receives too much
    cuts off the beginning without a word, and with it the rules."""
    config = library.settings.chat
    budget = config.context_tokens - config.max_answer_tokens - 64
    history = list(history)
    while True:
        messages = prompts.answer_messages(question, hits, language, history)
        if prompts.message_tokens(messages) <= budget or (not history and len(hits) == 1):
            return messages, hits
        if history:
            history.pop(0)
        else:
            hits = hits[:-1]


async def _history(library: Library, session_id: UUID | None) -> list[tuple[str, str]]:
    """Earlier questions and answers, oldest first. Turns without an answer carry nothing worth repeating."""
    turns = library.settings.retrieval.history_turns
    if session_id is None or turns == 0:
        return []
    async with library.db.session() as session:
        rows = await session.execute(
            select(ChatMessage.role, ChatMessage.content, ChatMessage.abstained)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.id.desc())
            .limit(turns * 2)
        )
        messages = list(rows)[::-1]
    return [
        (asked.content, answered.content)
        for asked, answered in itertools.pairwise(messages)
        if asked.role == "user" and answered.role == "assistant" and not answered.abstained
    ]


async def _finish(
    library: Library,
    question: Question,
    language: Language,
    sources: list[dict[str, Any]],
    reason: str | None,
    answer: str = "",
    citations: list[int] | None = None,
) -> Event:
    if reason is not None:
        answer = language.messages[reason]
    citations = citations or []
    session_id = await _store(library, question, sources, answer, citations, reason is not None)
    return "done", {
        "answer": answer,
        "abstained": reason is not None,
        "reason": reason,
        "citations": citations,
        "language": language.code,
        "session_id": str(session_id) if session_id else None,
    }


async def _store(
    library: Library,
    question: Question,
    sources: list[dict[str, Any]],
    answer: str,
    citations: list[int],
    abstained: bool,
) -> UUID | None:
    if question.profile_id is None:
        return None
    try:
        async with library.db.session.begin() as session:
            session_id = question.session_id
            if session_id is not None:
                session_id = await session.scalar(
                    update(ChatSession)
                    .where(ChatSession.id == session_id, ChatSession.profile_id == question.profile_id)
                    .values(updated_at=func.clock_timestamp())
                    .returning(ChatSession.id)
                )
            if session_id is None:
                session_id = await session.scalar(
                    insert(ChatSession)
                    .values(
                        profile_id=question.profile_id,
                        collection_id=question.scope.collection_id,
                        document_id=question.scope.document_id,
                        title=truncate(one_line(question.text), 80),
                    )
                    .returning(ChatSession.id)
                )
            common = {"session_id": session_id}
            await session.execute(
                insert(ChatMessage),
                [
                    {**common, "role": "user", "content": question.text, "sources": [], "citations": [],
                     "abstained": False},
                    {**common, "role": "assistant", "content": answer, "sources": sources, "citations": citations,
                     "abstained": abstained},
                ],
            )  # fmt: skip
            return session_id
    except DBAPIError:
        # The profile or its session was deleted meanwhile. The reader should still get the answer.
        log.warning("the conversation could not be stored", exc_info=True)
        return None
