"""Where documents come from. To add a source, put a module here that defines one `Source` subclass and
name it under `sources:` in the configuration; nothing else has to change."""

from __future__ import annotations

import importlib
import inspect
import pkgutil
from typing import Any

from learnlib.sources.base import Item, Param, Source

__all__ = ["Item", "Param", "Source", "available", "load_sources"]


def available() -> dict[str, type[Source]]:
    found: dict[str, type[Source]] = {}
    for module_info in pkgutil.iter_modules(__path__):
        if module_info.name == "base":
            continue
        module = importlib.import_module(f"{__name__}.{module_info.name}")
        for _, value in inspect.getmembers(module, inspect.isclass):
            if issubclass(value, Source) and value is not Source and value.__module__ == module.__name__:
                found[value.id] = value
    return found


def load_sources(enabled: dict[str, dict[str, Any] | None]) -> dict[str, Source]:
    known = available()
    sources: dict[str, Source] = {}
    for name, options in enabled.items():
        if name not in known:
            raise ValueError(f"unknown source {name!r} in the configuration; available: {', '.join(sorted(known))}")
        try:
            sources[name] = known[name](**(options or {}))
        except TypeError as error:
            raise ValueError(f"wrong settings for source {name!r}: {error}") from None
    return sources
