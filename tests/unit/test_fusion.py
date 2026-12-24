from uuid import UUID

import numpy as np

from learnlib.answer.summary import spread_evenly
from learnlib.retrieval.fusion import Hit, reciprocal_rank_fusion, select_diverse, spread, without_copies
from learnlib.topics import cluster, telling_words


def hit(n: int, document: int, fused: float, angle: float | None = None, content: str | None = None) -> Hit:
    angle = n if angle is None else angle
    content = content or f"text {n}"
    return Hit(
        chunk_id=n, document_id=UUID(int=document), collection_id=UUID(int=0), title=f"d{document}", page=None,
        content=content, content_hash=content, similarity=fused, fused=fused,
        vector=np.array([np.cos(angle), np.sin(angle)], dtype=np.float32),
    )  # fmt: skip


def test_fusion_prefers_what_both_rankings_find():
    scores = reciprocal_rank_fusion([["a", "b", "c"], ["c", "d"]], k=60)
    assert max(scores, key=scores.get) == "c"
    assert set(scores) == {"a", "b", "c", "d"}


def test_one_book_cannot_fill_every_place():
    hits = [hit(n, document=1, fused=1 - n / 100) for n in range(10)] + [hit(20, 2, 0.5), hit(21, 3, 0.4)]
    chosen = select_diverse(hits, count=4, max_per_document=2, balance=0.7)
    assert [h.title for h in chosen].count("d1") == 2
    assert {h.title for h in chosen} == {"d1", "d2", "d3"}


def test_the_limit_gives_way_when_there_is_only_one_book():
    hits = [hit(n, document=1, fused=1 - n / 100) for n in range(10)]
    assert len(select_diverse(hits, count=4, max_per_document=2, balance=0.7)) == 4
    assert select_diverse([], 4, 2, 0.7) == []


def test_near_copies_give_way_to_something_new():
    hits = [hit(1, 1, 1.0, angle=0), hit(2, 2, 0.99, angle=0.01), hit(3, 3, 0.8, angle=1.5)]
    assert [h.chunk_id for h in select_diverse(hits, 2, 2, 0.7)] == [1, 3]


def test_exact_copies_count_once():
    assert len(without_copies([hit(1, 1, 1, content="same"), hit(2, 2, 1, content="same")])) == 1


def test_spread_reorders_but_keeps_all():
    hits = [hit(n, 1, 1) for n in range(5)] + [hit(9, 2, 1)]
    result = spread(hits, 2)
    assert [h.chunk_id for h in result] == [0, 1, 9, 2, 3, 4]


def test_summary_excerpts_come_from_the_whole_document():
    excerpts = [f"part {n} " + "x" * 380 for n in range(100)]
    chosen = spread_evenly(excerpts, budget=1000)
    numbers = [int(c.split()[1]) for c in chosen]
    assert len(chosen) >= 8 and numbers[0] == 0 and numbers[-1] > 80
    assert spread_evenly(["a", "b"], 1000) == ["a", "b"]
    assert len(spread_evenly(["y" * 9000], 10)) == 1


def test_clusters_and_their_words():
    random = np.random.default_rng(0)
    centres = np.eye(8)[:3]
    vectors = np.concatenate([c + random.normal(scale=0.05, size=(10, 8)) for c in centres]).astype(np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    labels = cluster(vectors, 3)
    assert len(set(labels[:10])) == len(set(labels[10:20])) == len(set(labels[20:])) == 1
    assert len(set(labels)) == 3
    assert (cluster(np.ones((5, 4), dtype=np.float32) / 2, 3) == 0).all()

    from collections import Counter

    groups = [[Counter({"नदीको": 3, "नदी": 1, "common": 2})] * 2, [Counter({"forces": 3, "common": 2})] * 2]
    words = telling_words(groups, ("en", "ne"), 1)
    assert words == [["नदीको"], ["forces"]] or words == [["नदी"], ["forces"]]
