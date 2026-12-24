"""Word documents (.docx), with python-docx."""

from __future__ import annotations

import re
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from learnlib.parsers import legacy
from learnlib.parsers.base import Block, ParsedFile, ParseError, ParseOptions, Parser, UnreadableFont

MAX_UNPACKED_BYTES = 300 * 1024 * 1024
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
_SKIP = {_MC_FALLBACK, f"{_W}del", f"{_W}moveFrom", f"{_W}instrText", f"{_W}delText"}


class DocxParser(Parser):
    extension = ".docx"

    def parse(self, path: Path, options: ParseOptions) -> ParsedFile:
        import docx
        from docx.opc.exceptions import PackageNotFoundError

        try:
            with zipfile.ZipFile(path) as archive:
                if sum(item.file_size for item in archive.infolist()) > MAX_UNPACKED_BYTES:
                    raise ParseError("This Word file unpacks to more data than is safe to read.")
                if "word/document.xml" not in archive.namelist():
                    raise ParseError("This is not a Word document.")
            document = docx.Document(str(path))
        except ParseError:
            raise
        except (zipfile.BadZipFile, PackageNotFoundError, KeyError, ValueError, OSError) as error:
            raise ParseError("The Word file is damaged, or protected with a password.") from error

        reader = _Reader(document, options)
        blocks = list(reader.blocks(document.element.body))
        text = "\n".join(b.text for b in blocks)
        if not text.strip():
            raise ParseError("No text was found in this file. Pictures of text cannot be read.")
        legacy.refuse_unreadable(text)
        properties = document.core_properties
        metadata: dict[str, Any] = {}
        if properties.author and properties.author != "python-docx":
            metadata["authors"] = [a.strip() for a in re.split(r"[;,]", properties.author) if a.strip()]
        return ParsedFile(
            blocks=blocks,
            title=(properties.title or "").strip() or next((b.text for b in blocks[:3] if b.heading), None),
            metadata=metadata,
            warnings=[legacy.CONVERTED_WARNING] if reader.converted else [],
        )


class _Reader:
    """Walks the XML directly: python-docx leaves out text boxes, content controls and tracked insertions."""

    def __init__(self, document: Any, options: ParseOptions):
        self.options = options
        self.converted = False
        self.styles: dict[str, Any] = {s.style_id: s for s in document.styles if s.style_id}
        defaults = document.styles.element.find(f"{_W}docDefaults/{_W}rPrDefault/{_W}rPr")
        self.default_font = _font(defaults) if defaults is not None else None

    def blocks(self, parent: Any) -> Iterator[Block]:
        for child in parent:
            if child.tag == f"{_W}p":
                yield from self._paragraph(child)
            elif child.tag == f"{_W}tbl":
                for row in child.iter(f"{_W}tr"):
                    if next(a for a in row.iterancestors(f"{_W}tbl")) is not child:
                        continue  # rows of a nested table are part of the outer cell's text
                    cells = [
                        " ".join(b.text for b in self.blocks(cell)).replace("\n", " ")
                        for cell in row.iter(f"{_W}tc")
                        if next(a for a in cell.iterancestors(f"{_W}tr")) is row
                    ]
                    if any(cells):
                        yield Block(" | ".join(c for c in cells if c))
            elif child.tag not in _SKIP and len(child):
                yield from self.blocks(child)  # content controls, tracked insertions of whole paragraphs

    def _paragraph(self, paragraph: Any) -> Iterator[Block]:
        style = self.styles.get(_value(paragraph.find(f"{_W}pPr/{_W}pStyle")) or "Normal")
        boxes: list[Any] = []
        text = "".join(self._runs(paragraph, style, boxes)).strip()
        if text:
            yield Block(text, heading=_is_heading(style) or paragraph.find(f"{_W}pPr/{_W}outlineLvl") is not None)
        for box in boxes:
            yield from self.blocks(box)

    def _runs(self, element: Any, style: Any, boxes: list[Any]) -> Iterator[str]:
        for child in element:
            if child.tag in _SKIP:
                continue
            if child.tag == f"{_W}r":
                yield self._run(child, style, boxes)
            elif child.tag not in {f"{_W}pPr", f"{_W}rPr"} and len(child):
                yield from self._runs(child, style, boxes)

    def _run(self, run: Any, style: Any, boxes: list[Any]) -> str:
        out: list[str] = []
        stack = list(reversed(run))
        while stack:
            node = stack.pop()
            if node.tag == f"{_W}t":
                out.append(node.text or "")
            elif node.tag == f"{_W}tab":
                out.append(" ")
            elif node.tag in {f"{_W}br", f"{_W}cr"}:
                out.append("\n")
            elif node.tag == f"{_W}noBreakHyphen":
                out.append("-")
            elif node.tag == f"{_W}txbxContent":
                boxes.append(node)
            elif node.tag not in _SKIP and node.tag != f"{_W}rPr":
                stack.extend(reversed(node))
        text = "".join(out)
        if not text.strip():
            return text
        properties = run.find(f"{_W}rPr")
        font = (
            _font(properties)
            or self._style_font(_value(properties.find(f"{_W}rStyle")) if properties is not None else None)
            or self._style_font(style.style_id if style is not None else None)
            or self.default_font
            or ""
        )
        kind = self.options.font_kind(font)
        # Unicode Devanagari in such a font is already readable: Word swaps the font when showing it.
        if kind is None or any("\u0900" <= c <= "\u097f" for c in text):
            return text
        if kind == "legacy":
            raise UnreadableFont(legacy.LEGACY_FONT_MESSAGE.format(font=font))
        self.converted = True
        return legacy.convert_preeti(text)

    def _style_font(self, style_id: str | None) -> str | None:
        style = self.styles.get(style_id) if style_id else None
        for _ in range(20):  # a damaged file can contain a loop of base styles
            if style is None:
                return None
            if font := _font(style.element.find(f"{_W}rPr")):
                return font
            style = getattr(style, "base_style", None)
        return None


def _value(element: Any) -> str | None:
    return element.get(f"{_W}val") if element is not None else None


def _font(properties: Any) -> str | None:
    fonts = properties.find(f"{_W}rFonts") if properties is not None else None
    return (fonts.get(f"{_W}ascii") or fonts.get(f"{_W}hAnsi")) if fonts is not None else None


def _is_heading(style: Any) -> bool:
    for _ in range(20):
        if style is None:
            return False
        if re.match(r"(heading|title)\b", (style.name or "").lower()):
            return True
        style = getattr(style, "base_style", None)
    return False
