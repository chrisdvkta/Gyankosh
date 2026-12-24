"""Search, questions and summaries."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import StreamingResponse

from learnlib.answer.ask import Question, ask
from learnlib.answer.summary import summarize
from learnlib.api.deps import (
    Body,
    LibraryDep,
    OptionalProfile,
    check_language,
    cleaned,
    get_collection,
    get_document,
    one_line,
)
from learnlib.api.sse import EventStream
from learnlib.db.models import ChatSession
from learnlib.errors import InvalidInput, NotFound
from learnlib.retrieval.search import Scope, search, snippet

router = APIRouter()


async def _check_scope(session: AsyncSession, scope: Scope) -> None:
    if scope.collection_id is not None:
        await get_collection(session, scope.collection_id)
    if scope.document_id is not None:
        document = await get_document(session, scope.document_id)
        if scope.collection_id not in (None, document.collection_id):
            raise InvalidInput("The document is not in this collection.")


class SearchQuery(Body):
    query: one_line(1, 500)
    collection_id: UUID | None = None
    page: Annotated[int, Field(ge=1, le=1000)] = 1
    limit: Annotated[int, Field(ge=1, le=100)] = 20


@router.post("/search", tags=["search"])
async def search_library(body: SearchQuery, library: LibraryDep) -> dict[str, Any]:
    scope = Scope(collection_id=body.collection_id)
    async with library.db.session() as session:
        await _check_scope(session, scope)
        await library.require_current_index(session)
        hits = await search(library, session, body.query, scope)
    start = (body.page - 1) * body.limit
    return {
        "results": [
            {
                "document_id": hit.document_id,
                "collection_id": hit.collection_id,
                "title": hit.title,
                "snippet": snippet(hit.content, body.query, library.languages),
                "page": hit.page,
                "score": round(min(1.0, max(0.0, hit.similarity)), 4),
            }
            for hit in hits[start : start + body.limit]
        ],
        "page": body.page,
        "limit": body.limit,
        "has_more": len(hits) > start + body.limit,
    }


class NewQuestion(Body):
    question: cleaned(1, 2000)
    collection_id: UUID | None = None
    document_id: UUID | None = None
    session_id: UUID | None = None
    language: str | None = None


@router.post("/ask", tags=["ask"], response_class=StreamingResponse)
async def ask_library(body: NewQuestion, library: LibraryDep, profile_id: OptionalProfile) -> EventStream:
    """Server-sent events: `sources`, any number of `token`, then `done` or `error`."""
    check_language(library, body.language)
    scope = Scope(collection_id=body.collection_id, document_id=body.document_id)
    async with library.db.session() as session:
        await _check_scope(session, scope)
        if body.session_id is not None:
            own = select(ChatSession.id).where(ChatSession.id == body.session_id, ChatSession.profile_id == profile_id)
            if profile_id is None or await session.scalar(own) is None:
                raise NotFound("This conversation does not exist.")
        await library.require_current_index(session)
    question = Question(body.question, scope, body.language, profile_id, body.session_id)
    place = library.generation.reserve()
    return EventStream(ask(library, question, place), on_close=place.release)


class SummaryOptions(Body):
    language: str | None = None
    refresh: bool = False


@router.post("/documents/{document_id}/summary", tags=["documents"])
async def summarize_document(
    document_id: UUID, library: LibraryDep, body: SummaryOptions | None = None
) -> dict[str, Any]:
    body = body or SummaryOptions()
    async with library.db.session() as session:
        await get_document(session, document_id)
    return await summarize(library, document_id, check_language(library, body.language), body.refresh)
