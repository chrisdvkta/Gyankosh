"""Nepali typed in pre-Unicode fonts, where the letters are stored as Latin characters."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from learnlib.parsers.base import UnreadableFont
from learnlib.text import looks_like_legacy_font

LEGACY_FONT_MESSAGE = (
    "This file uses an old Nepali font ({font}) that is not Unicode, so its text cannot be read. "
    "Convert it to Unicode first, then add it again."
)
CONVERTED_WARNING = "Text in the Preeti font was converted to Unicode automatically. Some words may be wrong."


@lru_cache(maxsize=1)
def _converter() -> Any:
    from nepali_unicoder.convert import Converter

    return Converter(mode="preeti")


def convert_preeti(text: str) -> str:
    return "\n".join(_converter().convert(line) if line.strip() else line for line in text.split("\n"))


def refuse_unreadable(text: str) -> None:
    if looks_like_legacy_font(text):
        raise UnreadableFont(LEGACY_FONT_MESSAGE.format(font="Preeti, Kantipur or similar"))
