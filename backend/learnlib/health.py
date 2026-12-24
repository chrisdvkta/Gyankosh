"""Finds out what is wrong and says what to do about it. Used by /api/health and `learnlib doctor`."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

from learnlib.db.session import DB_ERRORS, connection_problem
from learnlib.errors import LibraryError
from learnlib.library import REINDEX_MESSAGE, Library

log = logging.getLogger(__name__)


async def check(library: Library, setup_problem: str | None = None) -> dict[str, Any]:
    problems: list[str] = []
    db = False
    try:
        db = await library.db.ping()
        if setup_problem:
            problems.append(setup_problem)
        else:
            async with library.db.session() as session:
                if not await library.index_is_current(session):
                    problems.append(REINDEX_MESSAGE)
    except (SQLAlchemyError, *DB_ERRORS) as error:
        log.debug("database check failed: %s", error)
        problems.append(setup_problem or connection_problem(error))
        db = False

    models_ok = True
    checked: dict[str, bool] = {}
    for role, model in (("chat", library.chat), ("embedding", library.embedder)):
        if model.config.base_url in checked:
            if not checked[model.config.base_url]:
                continue
        try:
            names = await model.installed_models()
            checked[model.config.base_url] = True
        except LibraryError:
            checked[model.config.base_url] = models_ok = False
            problems.append(f"The model server at {_without_password(model.config.base_url)} is not answering.")
            continue
        if names is not None and not model.is_installed(names):
            hint = f" Run: ollama pull {model.model}" if model.config.provider == "ollama" else ""
            problems.append(f"The {role} model {model.model} is not installed.{hint}")
    return {
        "status": "ok" if not problems else "degraded",
        "db": db,
        "ollama_ok": models_ok,
        "chat_model": library.chat.model,
        "embed_model": library.embedder.model,
        "problems": problems,
    }


def _without_password(url: str) -> str:
    scheme, _, rest = url.partition("://")
    return f"{scheme}://{rest.rpartition('@')[2]}"
