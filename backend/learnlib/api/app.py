"""The web application: API under /api, web interface under /."""

from __future__ import annotations

import asyncio
import logging
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import asyncpg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError
from starlette.exceptions import HTTPException
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from learnlib import __version__
from learnlib.api.docs_page import DOCS_PAGE
from learnlib.api.guard import Guard
from learnlib.api.routes import library as library_routes
from learnlib.api.routes import people, reading, status
from learnlib.config import Settings, get_settings
from learnlib.db.session import DB_ERRORS, DatabaseSetupError, connection_problem
from learnlib.declared import ensure_configured
from learnlib.errors import LibraryError
from learnlib.ingest.jobs import JobRunner
from learnlib.library import Library

log = logging.getLogger(__name__)

RETRY_SECONDS = 5


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title=settings.app.name,
        version=__version__,
        lifespan=_lifespan,
        openapi_url="/api/openapi.json",
        docs_url=None,  # the built-in pages load their scripts from a CDN
        redoc_url=None,
    )
    app.state.library = Library(settings)
    app.state.jobs = JobRunner(app.state.library)
    app.state.ready = False
    app.state.setup_problem = "The database is not set up yet."

    for module in (status, people, library_routes, reading):
        app.include_router(module.router, prefix="/api")
    app.add_api_route("/api/docs", _docs, include_in_schema=False)
    _add_error_handlers(app)
    _add_web_interface(app, settings.resolve(settings.server.static_dir))
    if settings.server.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.server.cors_origins,
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=["Content-Type", "X-Profile-Id", "X-Admin-Token"],
        )
    app.add_middleware(Guard, settings=settings)
    return app


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    library: Library = app.state.library
    # Uploads are buffered on disk; /tmp is often kept in memory, which a small computer does not have to spare.
    previous, tempfile.tempdir = tempfile.tempdir, str(library.source_context().temp_dir)
    if not await _set_up(app):
        app.state.setup_task = asyncio.create_task(_keep_trying(app))
    try:
        yield
    finally:
        if task := getattr(app.state, "setup_task", None):
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        if app.state.ready:
            await app.state.jobs.stop()
        await library.close()
        tempfile.tempdir = previous


async def _set_up(app: FastAPI) -> bool:
    library: Library = app.state.library
    try:
        await library.db.setup()
        await ensure_configured(library)
        await app.state.jobs.start()
    except DatabaseSetupError as error:
        app.state.setup_problem = str(error)
    except DB_ERRORS as error:
        log.debug("database not ready: %s", error)
        app.state.setup_problem = connection_problem(error)
    else:
        app.state.ready, app.state.setup_problem = True, None
        return True
    log.error("%s Trying again every %s seconds.", app.state.setup_problem, RETRY_SECONDS)
    return False


async def _keep_trying(app: FastAPI) -> None:
    """PostgreSQL may start after this program, for example after switching the computer on."""
    while not app.state.ready:
        await asyncio.sleep(RETRY_SECONDS)
        await _set_up(app)


async def _docs() -> HTMLResponse:
    return HTMLResponse(DOCS_PAGE)


# ---------------------------------------------------------------- errors


def _error(status_code: int, code: str, message: str, headers: Any = None) -> JSONResponse:
    return JSONResponse({"detail": message, "code": code}, status_code, headers=headers)


def _add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(LibraryError)
    async def library_error(_: Request, error: LibraryError) -> Response:
        return _error(error.status, error.code, error.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, error: RequestValidationError) -> Response:
        first = error.errors()[0]
        place = ".".join(str(p) for p in first["loc"] if p not in ("body", "query", "path"))
        return _error(422, "invalid_input", f"{place}: {first['msg']}" if place else first["msg"])

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, error: HTTPException) -> Response:
        if isinstance(error.__cause__, LibraryError):
            # FastAPI turns whatever happens while it reads a JSON body into a 400, also the guard's "too large".
            return _error(error.__cause__.status, error.__cause__.code, error.__cause__.message)
        code = {404: "not_found", 405: "bad_request", 413: "too_large"}.get(error.status_code, "bad_request")
        return _error(error.status_code, code, str(error.detail), error.headers)

    @app.exception_handler(asyncpg.PostgresError)
    async def database_refused(request: Request, error: Exception) -> Response:
        log.warning("database problem in %s: %s", request.url.path, type(error).__name__)
        return _error(503, "db_unavailable", "The database is not answering. Try again in a moment.")

    @app.exception_handler(DBAPIError)
    @app.exception_handler(OSError)
    async def database_error(request: Request, error: Exception) -> Response:
        connection = isinstance(error, OperationalError | InterfaceError | ConnectionError | TimeoutError) or getattr(
            error, "connection_invalidated", False
        )
        if connection:
            log.warning("database problem in %s: %s", request.url.path, type(error).__name__)
            return _error(503, "db_unavailable", "The database is not answering. Try again in a moment.")
        raise error


# ---------------------------------------------------------------- web interface


class _WebInterface(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "There is nothing at this address.")
        response = await super().get_response(path, scope)
        # File names under _next/static contain a hash of the content; pages must be checked for a new version.
        fixed = path.startswith("_next/static/") and response.status_code == 200
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable" if fixed else "no-cache"
        return response


def _add_web_interface(app: FastAPI, folder: Path) -> None:
    if (folder / "index.html").is_file():
        app.mount("/", _WebInterface(directory=folder, html=True), name="web")
        return
    log.warning("the web interface is not built (%s is missing); only the API is available", folder)

    @app.get("/", include_in_schema=False)
    async def no_interface() -> HTMLResponse:
        return HTMLResponse(
            "<!doctype html><title>Learning Library</title><p>The web interface has not been built. "
            'The API is running: <a href="/api/docs">reference</a>.</p>'
        )
