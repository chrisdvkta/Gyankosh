"""Files in a folder on this computer, including its subfolders."""

from __future__ import annotations

import asyncio
import hashlib
import os
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from learnlib import parsers
from learnlib.errors import InvalidInput
from learnlib.parsers.base import ParsedFile, ParseError
from learnlib.sources.base import Item, Param, Source, SourceContext


def hash_file(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _hash_limited(path: Path, limit: int) -> str:
    if path.stat().st_size > limit:
        raise ParseError(f"The file is larger than {limit // 1024 // 1024} MB.")
    return hash_file(path)


def file_item(path: Path, external_id: str, context: SourceContext, origin: str = "", name: str | None = None) -> Item:
    """An item for a file on disk. Problems with the file surface when it is read, not when it is listed.
    `name` is what people see, if that is not the `external_id`."""
    name = name or external_id

    async def content_hash() -> str:
        reason = parsers.unsupported_reason(path.name)
        if reason:
            raise ParseError(reason)
        return await asyncio.to_thread(_hash_limited, path, context.max_file_bytes)

    async def load() -> ParsedFile:
        return await context.parse(path, path.suffix.lower())

    return Item(
        external_id=external_id,
        label=name,
        content_hash=content_hash,
        load=load,
        origin=origin,
        filename=Path(name).name,
    )


class FolderSource(Source):
    id = "folder"
    name = "Folder"
    description = "PDF and Word files in a folder on this computer."
    importable = False
    params = (Param("path", "Folder", required=True, help="Subfolders are included."),)

    def _root(self, params: dict[str, Any]) -> Path:
        root = Path(params["path"]).expanduser().resolve()
        if not root.is_dir():
            raise InvalidInput(f"There is no folder {root}.")
        return root

    def complete_origin(self, params: dict[str, Any]) -> str | None:
        return str(self._root(params))

    async def items(self, params: dict[str, Any], context: SourceContext) -> AsyncIterator[Item]:
        root = self._root(params)
        for path in await asyncio.to_thread(_find, root):
            yield file_item(path, path.relative_to(root).as_posix(), context, origin=str(root))


def _find(root: Path) -> list[Path]:
    def fail(error: OSError) -> None:
        # Silently skipping an unreadable folder would remove its documents from the library.
        raise InvalidInput(f"The folder {error.filename} cannot be read.")

    found: list[Path] = []
    for folder, subfolders, names in os.walk(root, onerror=fail):
        subfolders[:] = sorted(d for d in subfolders if not d.startswith("."))
        for name in sorted(names):
            # "~$book.docx" is the lock file Word leaves next to an open document.
            if name.startswith((".", "~$")):
                continue
            path = Path(folder) / name
            if path.suffix.lower() in {*parsers.PARSERS, ".doc"} and path.is_file():
                found.append(path)
    return found
