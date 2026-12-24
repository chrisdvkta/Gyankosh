"""Cut a document into overlapping excerpts along sentence and section borders."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from learnlib.parsers.base import Block
from learnlib.text import clean, estimate_tokens, safe_cut, sentences


@dataclass(frozen=True)
class Excerpt:
    text: str
    page: int | None
    heading: str | None


@dataclass
class _Piece:
    text: str
    page: int | None
    tokens: int
    heading: bool = False
    new_paragraph: bool = False


def cut(blocks: Iterable[Block], max_tokens: int, overlap_tokens: int) -> list[Excerpt]:
    out: list[Excerpt] = []
    current: list[_Piece] = []
    heading: str | None = None
    fresh = 0  # pieces in `current` that are not repeated from the previous excerpt

    def size() -> int:
        return sum(p.tokens for p in current)

    def emit() -> None:
        nonlocal current, fresh
        if fresh:
            new = current[-fresh:]
            page = next((p.page for p in new if not p.heading), new[0].page)
            out.append(Excerpt(_join(current), page, heading))
        fresh = 0

    for piece in _pieces(blocks, max_tokens):
        if piece.heading:
            # Sections start a new excerpt, unless the last one is only a line or two. Headings that follow
            # one another stay together, so that a heading is never separated from its text.
            only_headings = all(p.heading for p in current)
            if not only_headings and size() > max_tokens * 0.15:
                emit()
                current = []
            heading = piece.text
        elif current and size() + piece.tokens > max_tokens:
            if all(p.heading for p in current):
                pass  # a heading with one very long sentence: keep both
            else:
                emit()
                current = _tail(current, min(overlap_tokens, max_tokens - piece.tokens))
        current.append(piece)
        fresh += 1
    if any(not p.heading for p in current[-fresh:]) or not out:
        emit()
    return out


def _tail(pieces: list[_Piece], budget: int) -> list[_Piece]:
    kept: list[_Piece] = []
    for piece in reversed(pieces):
        budget -= piece.tokens
        if budget < 0 or piece.heading:
            break
        kept.insert(0, piece)
    return kept


def _join(pieces: list[_Piece]) -> str:
    text = ""
    for piece in pieces:
        text += ("\n" if piece.new_paragraph else " ") + piece.text if text else piece.text
    return text


def _pieces(blocks: Iterable[Block], max_tokens: int) -> Iterator[_Piece]:
    for block in blocks:
        text = clean(block.text)
        if not any(c.isalnum() for c in text):
            continue
        if block.heading and estimate_tokens(text) <= max_tokens // 3:
            text = " ".join(text.split())
            yield _Piece(text, block.page, estimate_tokens(text), heading=True, new_paragraph=True)
            continue
        first = True
        for sentence in sentences(text):
            for part in _split_long(sentence, max_tokens):
                yield _Piece(part, block.page, estimate_tokens(part), new_paragraph=first)
                first = False


def _split_long(sentence: str, max_tokens: int) -> Iterator[str]:
    """Text without sentence marks (tables, bad extraction) still has to fit."""
    while estimate_tokens(sentence) > max_tokens:
        limit = max(1, int(len(sentence) * max_tokens / estimate_tokens(sentence)))
        while limit > 1 and estimate_tokens(sentence[:limit]) > max_tokens:
            limit = limit * 9 // 10
        position = sentence.rfind(" ", limit // 2, limit)
        if position <= 0:
            position = safe_cut(sentence, limit) or limit
        yield sentence[:position].strip()
        sentence = sentence[position:].strip()
    if sentence:
        yield sentence
