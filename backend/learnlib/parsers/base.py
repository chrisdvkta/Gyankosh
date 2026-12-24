"""What a file parser returns."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ParseError(Exception):
    """The file cannot be used. The message is shown to the person who added it."""


class UnreadableFont(ParseError):
    """The text is set in a pre-Unicode font, so whatever was read from this file before is garbage."""


@dataclass
class Block:
    """A paragraph, heading or table row."""

    text: str
    page: int | None = None
    heading: bool = False


@dataclass
class ParsedFile:
    blocks: list[Block]
    title: str | None = None
    page_count: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    incomplete: bool = False  # something could not be fetched just now: try again at the next import


def plain_font_name(name: str) -> str:
    return "".join(c for c in name.lower() if c.isalnum())


@dataclass(frozen=True)
class ParseOptions:
    preeti_fonts: tuple[str, ...] = ()
    legacy_fonts: tuple[str, ...] = ()

    def font_kind(self, name: str) -> str | None:
        """'preeti' (can be converted), 'legacy' (cannot) or None (ordinary Unicode font)."""
        # Embedded subsets are called e.g. "ABCDEF+Preeti-Bold".
        plain = plain_font_name(name.split("+", 1)[-1])
        for kind, fonts in (("preeti", self.preeti_fonts), ("legacy", self.legacy_fonts)):
            # An empty name would be part of every other one.
            if any((font := plain_font_name(configured)) and font in plain for configured in fonts):
                return kind
        return None


class Parser:
    extension: str

    def parse(self, path: Path, options: ParseOptions) -> ParsedFile:
        raise NotImplementedError
