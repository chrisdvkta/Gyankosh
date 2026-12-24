"""Hybrid search: by meaning (vectors) and by words (keywords), combined."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any
from uuid import UUID

import numpy as np
from sqlalchemy import ARRAY, Float, Select, Text, cast, func, select, text
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.ext.asyncio import AsyncSession

from learnlib.db.models import Chunk, Document, as_array
from learnlib.library import Library
from learnlib.retrieval.fusion import Hit, reciprocal_rank_fusion, select_diverse, spread, without_copies
from learnlib.text import is_stopword, keywords, quote_lexeme, truncate, words

MAX_QUERY_TERMS = 24


@dataclass(frozen=True)
class Scope:
    collection_id: UUID | None = None
    document_id: UUID | None = None

    def limit(self, statement: Select[Any]) -> Select[Any]:
        if self.document_id is not None:
            statement = statement.where(Chunk.document_id == self.document_id)
        if self.collection_id is not None:
            statement = statement.where(Chunk.collection_id == self.collection_id)
        return statement


async def is_empty(session: AsyncSession, scope: Scope) -> bool:
    return await session.scalar(scope.limit(select(Chunk.id)).limit(1)) is None


async def find_excerpts(library: Library, session: AsyncSession, question: str, scope: Scope) -> list[Hit]:
    """The excerpts to answer from. Empty if nothing in the library is relevant enough."""
    config = library.settings.retrieval
    hits = await _candidates(library, session, question, scope, config.candidates)
    relevant = without_copies(h for h in hits if _is_relevant(h, config.min_similarity))
    if not relevant:
        return []
    # An excerpt far below the best one is filler, and filler misleads a small model.
    floor = max(h.similarity for h in relevant) * 0.6
    relevant = [h for h in relevant if h.similarity >= floor or h.coverage >= 0.6]
    limit = config.excerpts if scope.document_id is not None else config.max_per_document
    return select_diverse(relevant, config.excerpts, limit, config.mmr_lambda)


async def search(library: Library, session: AsyncSession, query: str, scope: Scope) -> list[Hit]:
    """All results worth showing, best first."""
    config = library.settings.retrieval
    hits = await _candidates(library, session, query, scope, config.max_search_results)
    shown = without_copies(h for h in hits if h.similarity >= config.min_similarity or h.coverage >= 0.5)
    return spread(shown[: config.max_search_results], config.max_per_document)


def _is_relevant(hit: Hit, minimum: float) -> bool:
    # Rare words found literally (a name, a technical term) make up for a middling similarity.
    return hit.similarity >= minimum or (hit.coverage >= 0.6 and hit.similarity >= minimum * 0.75)


async def _candidates(library: Library, session: AsyncSession, query: str, scope: Scope, count: int) -> list[Hit]:
    vector = await library.embedder.embed_query(query)
    by_meaning = await _by_meaning(session, library.index_key, vector, scope, count)
    by_words = await _by_words(session, library, query, vector, scope, count)
    hits = {h.chunk_id: h for h in by_meaning}
    for hit in by_words:
        hits[hit.chunk_id] = replace(hits.get(hit.chunk_id, hit), coverage=hit.coverage)
    fused = reciprocal_rank_fusion(
        [[h.chunk_id for h in by_meaning], [h.chunk_id for h in by_words]], library.settings.retrieval.rrf_k
    )
    for key, score in fused.items():
        hits[key].fused = score
    return sorted(hits.values(), key=lambda h: (-h.fused, -h.similarity, h.chunk_id))


def _columns(vector: np.ndarray) -> Select[Any]:
    distance = Chunk.embedding.cosine_distance(vector)
    return select(
        Chunk.id, Chunk.document_id, Chunk.collection_id, Document.title, Chunk.page, Chunk.content,
        Chunk.content_hash, (1 - distance).label("similarity"), Chunk.embedding,
    ).join(Document, Document.id == Chunk.document_id)  # fmt: skip


def _hit(row: Any, coverage: float = 0.0) -> Hit:
    return Hit(
        chunk_id=row.id,
        document_id=row.document_id,
        collection_id=row.collection_id,
        title=row.title,
        page=row.page,
        content=row.content,
        content_hash=row.content_hash,
        similarity=float(row.similarity),
        vector=as_array(row.embedding),
        coverage=coverage,
    )


async def _by_meaning(session: AsyncSession, key: str, vector: np.ndarray, scope: Scope, count: int) -> list[Hit]:
    """An exact scan on purpose. It always finds the true best matches, also inside one small collection, where an
    approximate index may return too few; and a school library (up to about 100,000 excerpts) stays fast."""
    statement = scope.limit(_columns(vector).where(Chunk.index_key == key))
    statement = statement.order_by(Chunk.embedding.cosine_distance(vector), Chunk.id).limit(count)
    return [_hit(row) for row in await session.execute(statement)]


async def _by_words(
    session: AsyncSession, library: Library, query: str, vector: np.ndarray, scope: Scope, count: int
) -> list[Hit]:
    terms = query_terms(query, library.languages)
    if not terms:
        return []
    literals = [f"'{quote_lexeme(t)}'" for t in terms]
    weights = await _rarity(session, literals, scope)
    total = sum(weights)
    given = (
        func.unnest(cast(literals, ARRAY(Text)), cast(weights, ARRAY(Float)))
        .table_valued("term", "weight")
        .render_derived()
    )
    matches = Chunk.terms.op("@@")(cast(given.c.term, TSQUERY))
    # ts_rank grows slowly with repetition; the weights add what PostgreSQL lacks: rare words count more.
    rank = select(func.sum(given.c.weight * func.ts_rank(Chunk.terms, cast(given.c.term, TSQUERY), 1)))
    covered = select(func.sum(given.c.weight).filter(matches))
    statement = scope.limit(
        _columns(vector)
        .add_columns(
            rank.correlate(Chunk).scalar_subquery().label("rank"),
            covered.correlate(Chunk).scalar_subquery().label("covered"),
        )
        .where(Chunk.index_key == library.index_key)
        .where(Chunk.terms.op("@@")(cast(" | ".join(literals), TSQUERY)))
    )
    statement = statement.order_by(text("covered DESC, rank DESC"), Chunk.id).limit(count)
    return [_hit(row, coverage=float(row.covered) / total) for row in await session.execute(statement)]


async def _rarity(session: AsyncSession, literals: list[str], scope: Scope) -> list[float]:
    """How much each word tells: near 0 for words in every excerpt. This makes common words harmless in any
    language, without a complete stop-word list."""
    given = func.unnest(cast(literals, ARRAY(Text))).table_valued("term", with_ordinality="position").render_derived()
    matching = scope.limit(select(func.count()).select_from(Chunk)).where(
        Chunk.terms.op("@@")(cast(given.c.term, TSQUERY))
    )
    rows = await session.execute(
        select(matching.correlate(given).scalar_subquery()).select_from(given).order_by(given.c.position)
    )
    found = list(rows.scalars())
    total = await session.scalar(scope.limit(select(func.count()).select_from(Chunk))) or 0
    return [math.log(1 + (total - n + 0.5) / (n + 0.5)) for n in found]


def query_terms(query: str, codes: tuple[str, ...]) -> list[str]:
    kept = [w for w in words(query) if not is_stopword(w, codes) and (len(w) > 1 or w.isdecimal())]
    return list(dict.fromkeys(keywords(" ".join(kept), codes)))[:MAX_QUERY_TERMS]


def snippet(content: str, query: str, codes: tuple[str, ...], length: int = 280) -> str:
    """The part of an excerpt around the first word that was searched for."""
    content = " ".join(content.split())
    if len(content) <= length:
        return content
    wanted = set(query_terms(query, codes))
    tokens = content.split(" ")
    position = 0
    for index, token in enumerate(tokens):
        if wanted.intersection(keywords(token, codes)):
            position = len(" ".join(tokens[:index]))
            break
    start = max(0, min(position - length // 3, len(content) - length))
    if start:
        start = content.find(" ", start) + 1
        return "…" + truncate(content[start:], length - 1)
    return truncate(content, length)
