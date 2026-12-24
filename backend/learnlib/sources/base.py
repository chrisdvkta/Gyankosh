"""The interface of a source."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar, Literal

from learnlib.errors import InvalidInput
from learnlib.parsers.base import ParsedFile


@dataclass(frozen=True)
class Param:
    """An input the user can fill in. The web form is built from these."""

    name: str
    label: str
    type: Literal["string", "integer", "string_list"] = "string"
    required: bool = False
    default: Any = None
    help: str = ""
    minimum: int | None = None
    maximum: int | None = None

    def read(self, value: Any) -> Any:
        if value is None or value == "" or value == []:
            if self.required:
                raise InvalidInput(f"{self.label}: a value is needed.")
            return self.default
        if self.type == "integer":
            if isinstance(value, bool) or not isinstance(value, int | str):
                raise InvalidInput(f"{self.label}: a whole number is needed.")
            try:
                value = int(value)
            except ValueError:
                raise InvalidInput(f"{self.label}: a whole number is needed.") from None
            if (self.minimum is not None and value < self.minimum) or (
                self.maximum is not None and value > self.maximum
            ):
                raise InvalidInput(f"{self.label}: choose a number from {self.minimum} to {self.maximum}.")
            return value
        if self.type == "string_list":
            if isinstance(value, str):
                value = value.split(",")
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value) or len(value) > 50:
                raise InvalidInput(f"{self.label}: a list of words is needed.")
            return [v.strip()[:500] for v in value if v.strip()]
        if not isinstance(value, str):
            raise InvalidInput(f"{self.label}: text is needed.")
        return value.strip()[:500]


@dataclass
class Item:
    """One document a source offers. `load` is only called when it is new or changed."""

    external_id: str
    label: str  # shown in progress and error messages
    content_hash: Callable[[], Awaitable[str]]
    load: Callable[[], Awaitable[ParsedFile]]
    origin: str = ""
    filename: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    title: str | None = None


class Source(ABC):
    id: ClassVar[str]
    name: ClassVar[str]
    description: ClassVar[str]
    needs_network: ClassVar[bool] = False
    # False: only from the command line, e.g. because it reads any path on this computer.
    importable: ClassVar[bool] = True
    params: ClassVar[tuple[Param, ...]] = ()

    @abstractmethod
    def items(self, params: dict[str, Any], context: SourceContext) -> AsyncIterator[Item]:
        """List the documents, raising LibraryError if that is impossible."""

    def complete_origin(self, params: dict[str, Any]) -> str | None:
        """If `items` lists everything there is under an origin, that origin: stored documents from it that are
        no longer listed are then removed. None if the listing is only a selection, such as a web search."""
        return None

    def read_params(self, given: dict[str, Any]) -> dict[str, Any]:
        unknown = set(given) - {p.name for p in self.params}
        if unknown:
            raise InvalidInput(f"Unknown setting: {', '.join(sorted(unknown))}.")
        return {p.name: p.read(given.get(p.name)) for p in self.params}


@dataclass
class SourceContext:
    """What sources get from the program."""

    parse: Callable[[Path, str], Awaitable[ParsedFile]]
    temp_dir: Path
    max_file_bytes: int
