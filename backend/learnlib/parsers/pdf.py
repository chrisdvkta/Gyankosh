"""PDF files, with PDFium (BSD/Apache licensed)."""

from __future__ import annotations

import ctypes
import re
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from learnlib.parsers import legacy
from learnlib.parsers.base import Block, ParsedFile, ParseError, ParseOptions, Parser, UnreadableFont
from learnlib.text import broken_share, looks_like_legacy_font

MAX_PAGES = 5000


class PdfParser(Parser):
    extension = ".pdf"

    def parse(self, path: Path, options: ParseOptions) -> ParsedFile:
        import pypdfium2 as pdfium
        import pypdfium2.raw as raw

        try:
            pdf = pdfium.PdfDocument(path)
        except pdfium.PdfiumError as error:
            if raw.FPDF_GetLastError() == raw.FPDF_ERR_PASSWORD:
                raise ParseError("This PDF is protected with a password.") from error
            raise ParseError("This PDF is damaged and cannot be opened.") from error
        try:
            count = len(pdf)
            if count == 0:
                raise ParseError("This PDF has no pages.")
            if count > MAX_PAGES:
                raise ParseError(f"This PDF has {count} pages; the limit is {MAX_PAGES}. Split it first.")
            pages: list[str] = []
            unreadable: list[int] = []
            fonts_converted = False
            for index in range(count):
                try:
                    page = pdf[index]
                    text, converted = _PageReader(page, raw, options).text()
                    page.close()
                except pdfium.PdfiumError:
                    text, converted = "", False
                    unreadable.append(index + 1)
                fonts_converted |= converted
                pages.append(text)
            info = pdf.get_metadata_dict()
        finally:
            pdf.close()

        whole = "\n".join(pages)
        if not whole.strip():
            raise ParseError(
                "No text was found in this PDF. It is probably a scan: pages that are pictures cannot be read."
            )
        if broken_share(whole) > 0.05:
            raise ParseError("The text in this PDF is scrambled: its fonts do not say which letters they show.")
        warnings = [legacy.CONVERTED_WARNING] if fonts_converted else []
        legacy.refuse_unreadable(whole)
        empty = [n for n, text in enumerate(pages, start=1) if not text.strip()]
        if empty and len(empty) * 10 >= count:
            warnings.append(f"{len(empty)} of {count} pages have no text (pictures or blank) and were left out.")
        if unreadable:
            warnings.append(f"{len(unreadable)} damaged pages were left out.")
        lines = _without_running_headers([page.split("\n") for page in pages])
        blocks = [block for n, page in enumerate(lines, start=1) for block in _blocks(page, n)]
        title = (info.get("Title") or "").strip()
        author = (info.get("Author") or "").strip()
        return ParsedFile(
            blocks=blocks,
            title=title if _is_real_title(title) else None,
            page_count=count,
            metadata={"authors": [a.strip() for a in author.split(";") if a.strip()]} if author else {},
            warnings=warnings,
        )


# ---------------------------------------------------------------- characters of one page


@dataclass(slots=True)
class _Char:
    text: str
    index: int
    before: str  # "" nothing, a space "guessed" by PDFium, a "real" space character, or a new "line"
    left: float
    right: float
    bottom: float
    top: float
    size: float


class _PageReader:
    """Rebuilds the text of a page.

    PDFium guesses spaces from the gaps between glyphs. For Devanagari the guess is often wrong, in both
    directions: programs such as Chrome attach the text of a syllable to its first glyph only, so the vowel
    sign leaves a gap that looks like a space ("प्रका श"), and LibreOffice's real gaps are missed
    ("बिरुवालेसूर्यको"). Here gaps beside a Devanagari letter are measured again, counting as filled any
    space that is covered by a glyph without text.
    """

    SPACE_EM = 0.12  # a narrower gap is not a space. Real ones measure about 0.25 em

    def __init__(self, page: Any, raw: Any, options: ParseOptions):
        self.page = page
        self.raw = raw
        self.options = options
        self.textpage = page.get_textpage()
        self._glyphs: dict[int, list[tuple[float, float]]] | None = None

    def text(self) -> tuple[str, bool]:
        """The text of the page, and whether an old font was converted."""
        plain = self.textpage.get_text_range()
        kinds = self._font_kinds()
        has_devanagari = any("\u0900" <= c <= "\u097f" for c in plain)
        if not has_devanagari and not kinds:
            return _tidy(plain), False
        out: list[str] = []
        run: list[str] = []  # consecutive characters in a Preeti font, converted together

        def flush() -> None:
            if run:
                out.append(legacy.convert_preeti("".join(run)))
                run.clear()

        previous: _Char | None = None
        for current in _without_repeats(list(self._characters())):
            before = current.before
            if previous is not None and before == "line" and _same_line(previous, current):
                before = "guessed"  # a raised vowel sign made PDFium see a new line
            if before == "line":
                flush()
                out.append("\n")
            else:
                space = before != ""
                if (
                    previous is not None
                    and before != "real"
                    and (_is_devanagari(previous.text) or _is_devanagari(current.text))
                ):
                    space = self._is_space(previous, current)
                if space:
                    (run or out).append(" ")
            if kinds and kinds.get(self._font_name(current.index)) == "preeti":
                run.append(current.text)
            else:
                flush()
                out.append(current.text)
            previous = current
        flush()
        return _tidy("".join(out)), any(kind == "preeti" for kind in kinds.values())

    def _characters(self) -> Iterator[_Char]:
        """The visible characters, each with what PDFium saw before it."""
        raw, handle = self.raw, self.textpage.raw
        before = ""
        for index in range(self.textpage.count_chars()):
            char = _char(raw.FPDFText_GetUnicode(handle, index))
            if char in "\r\n":
                before = "line"
            elif char.isspace():
                if before != "line":
                    generated = raw.FPDFText_IsGenerated(handle, index) == 1
                    before = "guessed" if generated and before != "real" else "real"
            else:
                yield self._measure(index, char, before)
                before = ""

    def _measure(self, index: int, char: str, before: str) -> _Char:
        raw, handle = self.raw, self.textpage.raw
        left, bottom, right, top = self.textpage.get_charbox(index, loose=True)
        matrix = raw.FS_MATRIX()
        scale = 1.0
        if raw.FPDFText_GetMatrix(handle, index, matrix):
            scale = (matrix.a**2 + matrix.b**2) ** 0.5 or 1.0
        size = raw.FPDFText_GetFontSize(handle, index) * scale
        return _Char(char, index, before, left, right, bottom, top, size or max(top - bottom, 1.0))

    def _is_space(self, before: _Char, after: _Char) -> bool:
        gap = after.left - before.right
        threshold = self.SPACE_EM * max(before.size, after.size)
        if gap <= threshold:
            return False
        reached = before.right
        middle = (max(before.bottom, after.bottom) + min(before.top, after.top)) / 2
        for left, right in self._row(middle):
            if left <= reached + 0.05 * before.size:
                reached = max(reached, min(right, after.left))
        return after.left - reached > threshold

    def _row(self, y: float) -> list[tuple[float, float]]:
        """Horizontal extents of the text objects crossing height `y`, left to right."""
        if self._glyphs is None:
            rows: dict[int, list[tuple[float, float]]] = defaultdict(list)
            for item in self.page.get_objects(filter=[self.raw.FPDF_PAGEOBJ_TEXT]):
                left, bottom, right, top = item.get_bounds()
                if right - left > 0.01:
                    for step in range(int(bottom // 2), int(min(top, bottom + 200) // 2) + 1):
                        rows[step].append((left, right))
            for row in rows.values():
                row.sort()
            self._glyphs = rows
        return self._glyphs.get(int(y // 2), [])

    def _font_name(self, index: int) -> str:
        flags = ctypes.c_int()
        handle = self.textpage.raw
        length = self.raw.FPDFText_GetFontInfo(handle, index, None, 0, flags)
        if not length:
            return ""
        buffer = ctypes.create_string_buffer(length)
        self.raw.FPDFText_GetFontInfo(handle, index, buffer, length, flags)
        return buffer.value.decode("utf-8", "replace")

    def _font_kinds(self) -> dict[str, str]:
        """The pre-Unicode fonts that Latin-looking text on this page is set in."""
        kinds: dict[str, str] = {}
        for index in range(self.textpage.count_chars()):
            code = self.raw.FPDFText_GetUnicode(self.textpage.raw, index)
            if not 0x21 <= code < 0x900:
                continue
            name = self._font_name(index)
            if name in kinds:
                continue
            kind = self.options.font_kind(name)
            if kind == "legacy":
                raise UnreadableFont(legacy.LEGACY_FONT_MESSAGE.format(font=name.split("+", 1)[-1]))
            if kind:
                kinds[name] = kind
        return kinds


def _char(code: int) -> str:
    if code in (0x02, 0xFFFE):  # PDFium's mark for a hyphen at the end of a line
        return "\xad"
    if code == 0 or 0xD800 <= code <= 0xDFFF or code > 0x10FFFF:
        return "\ufffd"
    return chr(code)


def _same_line(before: _Char, after: _Char) -> bool:
    shared = min(before.top, after.top) - max(before.bottom, after.bottom)
    height = min(before.top - before.bottom, after.top - after.bottom)
    return shared > 0.6 * height and after.left > before.left


def _without_repeats(chars: list[_Char]) -> list[_Char]:
    """PDFium reports a syllable again for every separately placed vowel sign in it ("हुँदैहुँदै").

    A repeat jumps back to the left and lies over the first copy, which real text never does.
    """
    out: list[_Char] = []
    position = 0
    while position < len(chars):
        char = chars[position]
        if out and _is_devanagari(char.text) and char.left <= out[-1].left:
            length = _repeat_length(out[-24:], chars[position : position + 12])
            if length:
                position += length
                continue
        out.append(char)
        position += 1
    return out


def _repeat_length(recent: list[_Char], ahead: list[_Char]) -> int:
    for length in range(len(ahead), 1, -1):
        wanted = [c.text for c in ahead[:length]]
        for start in range(len(recent) - length, -1, -1):
            copy = recent[start : start + length]
            if [c.text for c in copy] != wanted:
                continue
            overlaps = ahead[0].left < copy[-1].right and copy[0].left < ahead[length - 1].right
            raised = ahead[0].bottom - copy[0].bottom
            if overlaps and 0.1 * ahead[0].size < abs(raised) < 1.2 * ahead[0].size:
                return length
    return 0


def _is_devanagari(char: str) -> bool:
    return "\u0900" <= char <= "\u097f" or "\ua8e0" <= char <= "\ua8ff"


def _tidy(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x02", "\xad").replace("\ufffe", "\xad")
    text = re.sub(r"\xad\s*\n\s*", "", text)  # a word cut at the end of a line
    text = text.replace("\xad", "")
    return re.sub(r"(?<=[a-z])-\n(?=[a-z])", "", text)


# ---------------------------------------------------------------- lines to paragraphs


def _without_running_headers(pages: list[list[str]]) -> list[list[str]]:
    """Drop lines such as the book title or page number that repeat at the edge of most pages."""
    pages = [[line.strip() for line in page if line.strip()] for page in pages]
    if len(pages) < 4:
        return pages

    def shape(line: str) -> str:
        return re.sub(r"\d+", "#", line).lower()  # \d also covers Devanagari digits

    seen = Counter(s for page in pages for s in {shape(line) for line in page[:2] + page[-2:]})
    limit = max(3, sum(1 for page in pages if page) * 0.5)
    repeated = {s for s, n in seen.items() if n >= limit and len(s) < 120}
    out = []
    for page in pages:
        edge = {0, 1, len(page) - 2, len(page) - 1}
        out.append([line for i, line in enumerate(page) if i not in edge or shape(line) not in repeated])
    return out


_ENDS_SENTENCE = re.compile(r"[.!?।॥:…][\"'”’)\]]*$")
_LIST_ITEM = re.compile(r"^(?:[•▪●○‣–*-]\s|\(?(?:\d{1,3}|[^\W\d_][^\W\d_]?)[.)]\s)")


def _blocks(lines: list[str], page: int) -> list[Block]:
    """Join the lines of a page into paragraphs. PDF files do not store them, so line lengths have to tell."""
    if not lines:
        return []
    usual = sorted(len(line) for line in lines)[int(len(lines) * 0.75)]
    blocks: list[Block] = []
    current: list[str] = []

    def close(heading: bool = False) -> None:
        if current:
            blocks.append(Block(" ".join(current), page=page, heading=heading))
            current.clear()

    for position, line in enumerate(lines):
        if current and _LIST_ITEM.match(line):
            close()
        current.append(line)
        if len(line) >= usual * 0.7:
            continue
        # A short line ends a paragraph. Alone it may be a heading, unless nothing follows.
        following = lines[position + 1] if position + 1 < len(lines) else ""
        close(heading=len(current) == 1 and _looks_like_heading(line, following))
    close()
    return blocks


def _looks_like_heading(line: str, following: str) -> bool:
    if not following or len(line) > 80 or line[0].islower() or following[0].islower():
        return False
    if _ENDS_SENTENCE.search(line) or _LIST_ITEM.match(line) or line[-1] in ",;-–":
        return False
    return sum(c.isalpha() for c in line) >= max(3, len(line) * 0.5)


def _is_real_title(title: str) -> bool:
    """Programs often store a file name or "untitled" as the title."""
    if len(title) < 3 or broken_share(title) > 0 or looks_like_legacy_font(title):
        return False
    return not re.search(
        r"(?i)\.(docx?|pdf|indd|pmd|p65|tex|dvi|html?|odt)$|^(untitled|microsoft word|document\d*$)", title
    )
