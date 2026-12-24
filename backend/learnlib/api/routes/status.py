from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from learnlib import __version__, languages
from learnlib.api.deps import admin_required
from learnlib.health import check
from learnlib.library import Library
from learnlib.parsers import PARSERS

router = APIRouter(tags=["status"])


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    return await check(request.app.state.library, setup_problem=request.app.state.setup_problem)


@router.get("/config")
async def config(request: Request) -> dict[str, Any]:
    library: Library = request.app.state.library
    settings = library.settings
    return {
        "app_name": settings.app.name,
        "version": __version__,
        "admin_required": admin_required(settings),
        "languages": [{"code": c, "name": languages.load(c).name} for c in library.languages],
        "upload": {
            "extensions": list(PARSERS),
            "max_file_mb": settings.ingest.max_file_mb,
            "max_files": settings.ingest.max_files,
        },
        "sources": [
            {
                "id": source.id,
                "name": source.name,
                "description": source.description,
                "needs_network": source.needs_network,
                "importable": source.importable,
                "params": [
                    {"name": p.name, "label": p.label, "type": p.type, "required": p.required, "default": p.default,
                     "help": p.help}
                    for p in source.params
                ],
            }
            for source in library.sources.values()
        ],
    }  # fmt: skip
