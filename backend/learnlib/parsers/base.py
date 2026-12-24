"""What a file parser returns."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ParseError(Exception):
    """The file cannot be used. The message is shown to the person who added it."""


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


@dataclass(frozen=True)
class ParseOptions:
    preeti_fonts: tuple[str, ...] = ()
    legacy_fonts: tuple[str, ...] = ()

    def font_kind(self, name: str) -> str | None:
        """'preeti' (can be converted), 'legacy' (cannot) or None (ordinary Unicode font)."""
        # Embedded subsets are called e.g. "ABCDEF+Preeti-Bold".
        plain = "".join(c for c in name.split("+", 1)[-1].lower() if c.isalnum())
        if any(font in plain for font in self.preeti_fonts):
            return "preeti"
        if any(font in plain for font in self.legacy_fonts):
            return "legacy"
        return None


class Parser:
    extension: str

    def parse(self, path: Path, options: ParseOptions) -> ParsedFile:
        raise NotImplementedError
