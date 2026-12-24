import itertools

from learnlib.ingest.chunking import cut
from learnlib.parsers.base import Block
from learnlib.text import estimate_tokens


def sentence(n: int) -> str:
    return f"Sentence number {n} says something about topic {n}."


def test_everything_is_kept_and_nothing_is_too_long():
    blocks = [Block(" ".join(sentence(n) for n in range(i, i + 7)), page=i // 7 + 1) for i in range(0, 210, 7)]
    excerpts = cut(blocks, 120, 30)
    joined = " ".join(e.text for e in excerpts)
    assert all(sentence(n) in joined for n in range(210))
    assert all(estimate_tokens(e.text) <= 130 for e in excerpts)


def test_neighbours_overlap_by_whole_sentences():
    excerpts = cut([Block(" ".join(sentence(n) for n in range(40)))], 120, 30)
    for before, after in itertools.pairwise(excerpts):
        first = after.text.split(". ")[0]
        assert first in before.text


def test_page_is_where_the_new_text_starts():
    blocks = [
        Block(" ".join(sentence(n) for n in range(6)), page=1),
        Block(" ".join(map(sentence, range(6, 30))), page=2),
    ]
    excerpts = cut(blocks, 100, 30)
    assert excerpts[0].page == 1
    assert excerpts[-1].page == 2


def test_sections_are_kept_apart_and_named():
    blocks = [
        Block("Water", heading=True),
        Block(" ".join(sentence(n) for n in range(6))),
        Block("Air", heading=True),
        Block("Wind is moving air. It is caused by heat."),
    ]
    excerpts = cut(blocks, 200, 30)
    assert [e.heading for e in excerpts] == ["Water", "Air"]
    assert excerpts[1].text == "Air\nWind is moving air. It is caused by heat."


def test_nepali_is_cut_at_the_danda():
    text = "नेपाल दक्षिण एसियामा पर्छ। यहाँ धेरै हिमाल छन्। " * 30
    for excerpt in cut([Block(text)], 100, 20):
        assert excerpt.text.endswith("।")


def test_text_without_sentences_still_fits():
    for text in ("word " * 3000, "क्षेत्रीय" * 1500, "x" * 5000):
        excerpts = cut([Block(text)], 100, 20)
        assert all(estimate_tokens(e.text) <= 101 for e in excerpts)
        assert "".join(e.text for e in excerpts).replace(" ", "").startswith(text.replace(" ", "")[:300])


def test_empty_and_heading_only_documents():
    assert cut([], 100, 20) == []
    assert cut([Block("  "), Block("***")], 100, 20) == []
    assert [e.text for e in cut([Block("Only a title", heading=True)], 100, 20)] == ["Only a title"]


def test_a_trailing_heading_is_not_an_excerpt_of_its_own():
    excerpts = cut([Block(" ".join(sentence(n) for n in range(8))), Block("Index", heading=True)], 200, 20)
    assert len(excerpts) == 1
