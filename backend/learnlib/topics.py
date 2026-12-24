"""Group the documents of a collection by subject and name the groups after their most telling words."""

from __future__ import annotations

import asyncio
import math
from collections import Counter
from typing import Any
from uuid import UUID, uuid4

import numpy as np
from sqlalchemy import delete, func, insert, select, update

from learnlib.db.models import Chunk, Collection, Document, Topic, TopicDocument, as_array
from learnlib.library import Library
from learnlib.text import is_stopword, stem, words

EXCERPTS_PER_DOCUMENT = 30
MAX_DOCUMENTS = 20_000


async def refresh_if_stale(library: Library, collection_id: UUID) -> None:
    """After adding material. Also catches up if the program was stopped before the last refresh."""
    async with library.db.session() as session:
        collection = await session.get(Collection, collection_id)
    if collection is None or collection.documents_changed_at is None:
        return
    if collection.topics_generated_at is None or collection.documents_changed_at > collection.topics_generated_at:
        await refresh_topics(library, collection_id)


async def refresh_topics(library: Library, collection_id: UUID) -> None:
    config = library.settings.topics
    async with library.db.session() as session:
        # Read first: a document added from here on must leave the topics marked as stale.
        started = await session.scalar(select(func.clock_timestamp()))
        rows = (
            await session.execute(
                select(Document.id, Document.title, Document.embedding)
                .where(
                    Document.collection_id == collection_id,
                    Document.embedding.is_not(None),
                    Document.index_key == library.index_key,
                )
                .order_by(Document.id)
                .limit(MAX_DOCUMENTS)
            )
        ).all()
        groups: list[dict[str, Any]] = []
        if len(rows) >= config.min_documents:
            vectors = np.stack([as_array(r.embedding) for r in rows])
            count = min(config.max_topics, max(2, round(math.sqrt(len(rows) / 2))))
            labels = await asyncio.to_thread(cluster, vectors, count)
            texts: dict[UUID, Counter[str]] = {r.id: Counter() for r in rows}
            for row in rows:
                contents = await session.scalars(
                    select(Chunk.content)
                    .where(Chunk.document_id == row.id)
                    .order_by(Chunk.ordinal)
                    .limit(EXCERPTS_PER_DOCUMENT)
                )
                text = "\n".join([row.title, *contents])
                texts[row.id] = await asyncio.to_thread(_count_words, text, library.languages)
            members: dict[int, list[UUID]] = {}
            for row, label in zip(rows, labels, strict=True):
                members.setdefault(int(label), []).append(row.id)
            ordered = sorted(members.values(), key=lambda ids: (-len(ids), str(ids[0])))
            telling = await asyncio.to_thread(
                telling_words, [[texts[i] for i in ids] for ids in ordered], library.languages, config.keywords
            )
            groups = [{"ids": ids, "keywords": found} for ids, found in zip(ordered, telling, strict=True)]
    async with library.db.session.begin() as session:
        # Locks the collection, so that two refreshes at once cannot leave two sets of topics.
        exists = await session.scalar(select(Collection.id).where(Collection.id == collection_id).with_for_update())
        if exists is None:
            return
        await session.execute(delete(Topic).where(Topic.collection_id == collection_id))
        present = set(await session.scalars(select(Document.id).where(Document.collection_id == collection_id)))
        for position, group in enumerate(groups):
            ids = [i for i in group["ids"] if i in present]
            if not ids:
                continue
            topic_id = uuid4()
            name = ", ".join(group["keywords"][:3]) or f"{position + 1}"
            await session.execute(
                insert(Topic).values(
                    id=topic_id, collection_id=collection_id, position=position, name=name, keywords=group["keywords"]
                )
            )
            await session.execute(insert(TopicDocument), [{"topic_id": topic_id, "document_id": i} for i in ids])
        await session.execute(
            update(Collection).where(Collection.id == collection_id).values(topics_generated_at=started)
        )


def cluster(vectors: np.ndarray, count: int, rounds: int = 50, attempts: int = 4) -> np.ndarray:
    """Spherical k-means. Written out here because scikit-learn would triple the size of the installation."""
    count = min(count, len(np.unique(vectors, axis=0)))
    best_labels, best_score = np.zeros(len(vectors), dtype=int), -np.inf
    for attempt in range(attempts):
        random = np.random.default_rng(attempt)  # fixed seeds: the same documents give the same topics
        centres = _spread_centres(vectors, count, random)
        labels = np.full(len(vectors), -1)
        for _ in range(rounds):
            similarity = vectors @ centres.T
            new = similarity.argmax(axis=1)
            if (new == labels).all():
                break
            labels = new
            for k in range(count):
                group = vectors[labels == k]
                if len(group):
                    centre = group.sum(axis=0)
                    centres[k] = centre / (np.linalg.norm(centre) or 1.0)
        score = float((vectors @ centres.T).max(axis=1).sum())
        if score > best_score:
            best_labels, best_score = labels, score
    return best_labels


def _spread_centres(vectors: np.ndarray, count: int, random: np.random.Generator) -> np.ndarray:
    """k-means++ start: each centre is likely to be far from those already chosen."""
    chosen = [int(random.integers(len(vectors)))]
    while len(chosen) < count:
        distance = np.clip(1 - (vectors @ vectors[chosen].T).max(axis=1), 0, None).astype(np.float64)
        distance[chosen] = 0
        total = distance.sum()
        if total <= 0:
            break
        chosen.append(int(random.choice(len(vectors), p=distance / total)))
    return vectors[chosen].copy()


def _count_words(text: str, codes: tuple[str, ...]) -> Counter[str]:
    return Counter(w for w in words(text) if len(w) > 2 and not w[0].isdecimal() and not is_stopword(w, codes))


def telling_words(groups: list[list[Counter[str]]], codes: tuple[str, ...], count: int) -> list[list[str]]:
    """For each group the words that are common in it and rare in the others, without their ending if possible."""
    documents = sum(len(g) for g in groups)
    forms: dict[str, Counter[str]] = {}
    in_documents: Counter[str] = Counter()
    per_group: list[Counter[str]] = []
    spread: list[Counter[str]] = []
    for group in groups:
        weight: Counter[str] = Counter()
        found_in: Counter[str] = Counter()
        for document in group:
            stems: Counter[str] = Counter()
            for word, n in document.items():
                base = stem(word, codes)
                stems[base] += n
                forms.setdefault(base, Counter())[word] += n
            total = sum(stems.values()) or 1
            for base, n in stems.items():
                weight[base] += n / total  # a long document does not outvote a short one
                found_in[base] += 1
            in_documents.update(stems.keys())
        per_group.append(weight)
        spread.append(found_in)
    out = []
    for group, weight, found_in in zip(groups, per_group, spread, strict=True):
        scores = {
            base: w * math.log(1 + documents / in_documents[base]) * (found_in[base] / len(group)) ** 0.5
            for base, w in weight.items()
        }
        ranked = sorted(scores, key=lambda b: (-scores[b], b))[:count]
        out.append([min(forms[b], key=lambda f: (f != b, -forms[b][f], len(f), f)) for b in ranked])
    return out
