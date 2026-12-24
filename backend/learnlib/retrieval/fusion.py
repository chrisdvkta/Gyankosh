"""Choosing among candidates. Pure functions, no database."""

from __future__ import annotations

from collections import Counter
from collections.abc import Hashable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import numpy as np


@dataclass
class Hit:
    chunk_id: int
    document_id: UUID
    collection_id: UUID
    title: str
    page: int | None
    content: str
    content_hash: str
    similarity: float  # cosine, -1 to 1
    vector: np.ndarray = field(repr=False)
    # Share of the question's words found here, rare words counting more. 0 if found by meaning only.
    coverage: float = 0.0
    fused: float = 0.0


def reciprocal_rank_fusion(rankings: Iterable[Sequence[Hashable]], k: int) -> dict[Any, float]:
    """Combine rankings whose scores cannot be compared. Best possible score with n rankings: n / (k + 1)."""
    scores: dict[Any, float] = {}
    for ranking in rankings:
        for rank, key in enumerate(ranking, start=1):
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
    return scores


def without_copies(hits: Iterable[Hit]) -> list[Hit]:
    """The same passage in two files is one piece of evidence, not two."""
    seen: set[str] = set()
    out = []
    for hit in hits:
        if hit.content_hash not in seen:
            seen.add(hit.content_hash)
            out.append(hit)
    return out


def select_diverse(hits: Sequence[Hit], count: int, max_per_document: int, balance: float) -> list[Hit]:
    """Maximal marginal relevance with a limit per document.

    The limit gives way only when no other document has anything relevant left, so a thick book cannot crowd
    out a thin one, yet a library with one relevant book still fills every place.
    """
    if not hits:
        return []
    best = max(h.fused for h in hits) or 1.0
    remaining = list(hits)
    chosen: list[Hit] = []
    used: Counter[UUID] = Counter()
    while remaining and len(chosen) < count:
        allowed = [h for h in remaining if used[h.document_id] < max_per_document] or remaining

        def value(hit: Hit) -> float:
            repeated = max((float(hit.vector @ c.vector) for c in chosen), default=0.0)
            return balance * hit.fused / best - (1 - balance) * repeated

        pick = max(allowed, key=value)
        chosen.append(pick)
        used[pick.document_id] += 1
        remaining = [h for h in remaining if h is not pick]
    return chosen


def spread(hits: Sequence[Hit], max_in_a_row: int) -> list[Hit]:
    """Keep the ranking, but move a document's hits back when it would fill several places in a row."""
    waiting = list(hits)
    out: list[Hit] = []
    while waiting:
        tail = [h.document_id for h in out[-max_in_a_row:]]
        blocked = tail[0] if len(tail) == max_in_a_row and len(set(tail)) == 1 else None
        index = next((i for i, h in enumerate(waiting) if h.document_id != blocked), 0)
        out.append(waiting.pop(index))
    return out
