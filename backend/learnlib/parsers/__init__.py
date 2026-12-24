"""File formats. Each file is read in a separate, limited process: a damaged PDF can crash or hang a parser."""

from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import asdict
from pathlib import Path

from learnlib.config import IngestConfig
from learnlib.parsers.base import Block, ParsedFile, ParseError, ParseOptions, Parser, UnreadableFont
from learnlib.parsers.docx import DocxParser
from learnlib.parsers.pdf import PdfParser

PARSERS: dict[str, Parser] = {p.extension: p for p in (PdfParser(), DocxParser())}
# Bump when a parser changes what it returns: stored documents are then processed again on the next ingest.
PARSER_VERSION = 1

_OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
OLD_WORD_MESSAGE = "Old Word files (.doc) are not supported. Open the file in Word or LibreOffice and save it as .docx."


def unsupported_reason(filename: str) -> str | None:
    """Why a file with this name cannot be added, or None if it can."""
    suffix = Path(filename).suffix.lower()
    if suffix in PARSERS:
        return None
    if suffix == ".doc":
        return OLD_WORD_MESSAGE
    return f"{Path(filename).name}: only {' and '.join(e[1:].upper() for e in PARSERS)} files are supported."


def _check_content(path: Path, suffix: str) -> None:
    """The extension can lie, so look at the first bytes."""
    with path.open("rb") as file:
        head = file.read(1024)
    if not head:
        raise ParseError("The file is empty.")
    if head.startswith(_OLE_MAGIC):
        # An encrypted .docx is wrapped in the same container as an old .doc.
        raise ParseError(f"The file is protected with a password, or is an old Word file. {OLD_WORD_MESSAGE}")
    if suffix == ".pdf" and b"%PDF-" not in head:
        raise ParseError("This is not a PDF file, although its name says so.")
    if suffix == ".docx" and not head.startswith(b"PK"):
        raise ParseError("This is not a Word document, although its name says so.")


def parse_here(path: Path, suffix: str, options: ParseOptions) -> ParsedFile:
    _check_content(path, suffix)
    return PARSERS[suffix].parse(path, options)


async def parse_file(path: Path, suffix: str, config: IngestConfig) -> ParsedFile:
    """Parse in a child process with a time and memory limit."""
    options = {"preeti_fonts": config.preeti_fonts, "legacy_fonts": config.legacy_fonts}
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "learnlib.parsers.worker", str(path), suffix, str(config.parse_memory_mb),
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
    )  # fmt: skip
    try:
        async with asyncio.timeout(config.parse_timeout_seconds):
            output, _ = await process.communicate(json.dumps(options).encode())
    except TimeoutError:
        raise ParseError("Reading this file took too long.") from None
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    try:
        result = json.loads(output)
    except ValueError:
        raise ParseError("The file could not be read. It may be damaged or too complex.") from None
    if "error" in result:
        raise (UnreadableFont if result.get("font") else ParseError)(result["error"])
    return ParsedFile(**{**result, "blocks": [Block(**b) for b in result["blocks"]]})


def dump(parsed: ParsedFile) -> bytes:
    return json.dumps(asdict(parsed)).encode()
