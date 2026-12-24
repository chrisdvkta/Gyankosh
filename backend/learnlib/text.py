"""Text handling shared by ingestion and search: cleaning, sentences, keywords."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections.abc import Iterable, Iterator
from functools import lru_cache

from learnlib import languages

# Bump when `keywords` changes: `learnlib reindex` is then needed.
ANALYZER_VERSION = 1

ZERO_WIDTH_JOINERS = "\u200c\u200d"  # they change how Devanagari conjuncts are drawn, so the shown text keeps them
_DROP = {
    code: None
    for code in (
        *range(0x00, 0x09), 0x0B, 0x0C, *range(0x0E, 0x20), *range(0x7F, 0xA0), 0xAD, 0x200B, 0x200E, 0x200F,
        *range(0x202A, 0x202F), *range(0x2060, 0x2065), 0xFEFF, 0xFFFE, 0xFFFF,
    )
}  # fmt: skip
_LATIN_LIGATURES = {chr(c): unicodedata.normalize("NFKC", chr(c)) for c in range(0xFB00, 0xFB07)}
_SPACES = re.compile(r"[^\S\n]+")


def clean(text: str) -> str:
    """Unicode NFC, no control or invisible characters, tidy white space. Line breaks are kept."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u2028", "\n").replace("\u2029", "\n\n")
    text = text.translate(_DROP).translate(str.maketrans(_LATIN_LIGATURES))
    # A lone surrogate cannot be stored in PostgreSQL.
    text = text.encode("utf-8", "ignore").decode("utf-8")
    text = _SPACES.sub(" ", unicodedata.normalize("NFC", text))
    text = re.sub(r" ?\n ?", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def one_line(text: str) -> str:
    return " ".join(text.split())


def truncate(text: str, limit: int) -> str:
    """Shorten at a word boundary. Never cuts between a letter and its vowel sign."""
    text = one_line(text)
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    if not text[limit - 1].isspace():
        head, space, _ = cut.rpartition(" ")
        cut = head if space and len(head) > limit // 2 else cut[: safe_cut(text, limit - 1)]
    return cut.rstrip() + "…"


def safe_cut(text: str, position: int) -> int:
    """The closest position at or before `position` that does not split a grapheme (letter plus marks)."""
    while 0 < position < len(text) and (
        unicodedata.category(text[position]).startswith("M")
        or text[position] in ZERO_WIDTH_JOINERS
        or text[position - 1] in ZERO_WIDTH_JOINERS
        or unicodedata.combining(text[position - 1]) == 9  # virama: the next consonant belongs to the cluster
    ):
        position -= 1
    return position


# ---------------------------------------------------------------- sentences

_DANDA = "।॥"
_SENTENCE_END = re.compile(
    rf"(?<=[{_DANDA}])[\s\"'”’)]*(?=\S)"  # a danda ends a sentence even without a space after it
    r"|(?<=[!?])\s+"
    r"|(?<=\.)\s+(?=[\"'“‘(\[]?[^\Wa-z])"
    r"|(?<=[.!?][\"'”’)])\s+(?=[^\Wa-z])"
)


@lru_cache(maxsize=1)
def _abbreviation() -> re.Pattern[str]:
    known = [a for code in languages.available() for a in languages.load(code).abbreviations]
    return re.compile(rf"(?:^|[\s(\"'“‘])(?:[^\W\d_a-z]|{'|'.join(map(re.escape, known))})\.$")


def sentences(paragraph: str) -> list[str]:
    paragraph = one_line(paragraph)
    parts: list[str] = []
    start = 0
    for match in _SENTENCE_END.finditer(paragraph):
        piece = paragraph[start : match.end()].strip()
        if not piece or _abbreviation().search(piece):
            continue
        parts.append(piece)
        start = match.end()
    if paragraph[start:].strip():
        parts.append(paragraph[start:].strip())
    return parts


def estimate_tokens(text: str) -> int:
    """A rough model-token count that does not need the tokenizer. Errs on the high side."""
    ascii_chars = sum(1 for c in text if ord(c) < 128)
    return int(ascii_chars / 3.8 + (len(text) - ascii_chars) / 2.2) + 1


# ---------------------------------------------------------------- keywords


def _mark_ranges() -> str:
    """All combining marks as a character class. Python's \\w leaves them out, which would split Nepali words."""
    out: list[str] = []
    start = previous = None
    for code in range(0x300, 0x11A00):
        if not unicodedata.category(chr(code)).startswith("M"):
            continue
        if previous is not None and code == previous + 1:
            previous = code
            continue
        if start is not None:
            out.append(f"{chr(start)}-{chr(previous)}")
        start = previous = code
    out.append(f"{chr(start)}-{chr(previous)}")
    return "".join(out)


_WORD = re.compile(rf"[^\W_](?:[^\W_]|[{_mark_ranges()}])*")


def words(text: str) -> Iterator[str]:
    """Lower-case words with digits of every script turned into 0-9."""
    text = unicodedata.normalize("NFC", text).lower()
    for joiner in ZERO_WIDTH_JOINERS:
        text = text.replace(joiner, "")
    for match in _WORD.finditer(text):
        word = match.group()
        if not word.isascii():
            word = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in word)
        yield word


@lru_cache(maxsize=50_000)
def stem(word: str, codes: tuple[str, ...]) -> str:
    """A light, language-file driven normalisation so that inflected forms of a word match."""
    script = languages.script_of_word(word)
    for lang in map(languages.load, codes):
        if lang.script != script:
            continue
        for _ in range(3):
            for suffix in lang.suffixes:
                if word.endswith(suffix) and len(word) - len(suffix) >= 3:
                    word = word[: -len(suffix)]
                    break
            else:
                break
        for old, new in lang.folds.items():
            word = word.replace(old, new)
        break
    return word


def analyzer_key(codes: Iterable[str]) -> str:
    """Changes whenever `keywords` would give other results for the same text."""
    rules = [(lang.script, lang.suffixes, sorted(lang.folds.items())) for lang in map(languages.load, codes)]
    return hashlib.sha256(repr((ANALYZER_VERSION, rules)).encode()).hexdigest()[:8]


@lru_cache(maxsize=8)
def _stopwords(codes: tuple[str, ...]) -> frozenset[str]:
    listed = frozenset().union(*(languages.load(c).stopwords for c in codes))
    return listed | {stem(w, codes) for w in listed}


def is_stopword(word: str, codes: tuple[str, ...]) -> bool:
    return word in _stopwords(codes) or stem(word, codes) in _stopwords(codes)


def keywords(text: str, codes: tuple[str, ...]) -> list[str]:
    """Normalised words for keyword search, in order. The same function is used for documents and questions."""
    return [stem(w, codes)[:200] for w in words(text)]


def tsvector_literal(terms: Iterable[str]) -> str:
    """A PostgreSQL tsvector built here, because its own parser depends on the database locale for Nepali."""
    positions: dict[str, list[int]] = {}
    for position, term in enumerate(terms, start=1):
        places = positions.setdefault(term, [])
        if len(places) < 255 and position < 16_384:
            places.append(position)
    return " ".join(
        f"'{quote_lexeme(term)}'" + (":" + ",".join(map(str, places)) if places else "")
        for term, places in positions.items()
    )


def quote_lexeme(term: str) -> str:
    return term.replace("\\", "\\\\").replace("'", "''")


# ---------------------------------------------------------------- pre-Unicode fonts

_COMMON_ENGLISH = frozenset("the of and to in is a for that with as are on by be this it from or an we".split())
_SYMBOL_IN_WORD = re.compile(r"[^\W\d_][\[\]{}|;/\\\"'+~`<>=^]+|[\[\]{}|;/\\\"+~`<>=^]+[^\W\d_]")


def looks_like_legacy_font(text: str) -> bool:
    """True if Latin text is really Nepali typed in a font such as Preeti, e.g. `g]kfn ;/sf/`."""
    tokens = [t for t in text.split() if any(c.isascii() and c.isalpha() for c in t)]
    if len(tokens) < 12:
        return False
    odd = sum(1 for t in tokens if _SYMBOL_IN_WORD.search(t.rstrip("'\";/)]}"))) / len(tokens)
    english = sum(1 for t in tokens if t.lower().strip(".,;:()") in _COMMON_ENGLISH) / len(tokens)
    return odd > 0.3 and english < 0.03


def broken_share(text: str) -> float:
    """Share of characters without a meaning: replacement, private use, unassigned."""
    visible = [c for c in text if not c.isspace()]
    if not visible:
        return 0.0
    bad = sum(1 for c in visible if c == "\ufffd" or unicodedata.category(c) in {"Co", "Cn"})
    return bad / len(visible)
