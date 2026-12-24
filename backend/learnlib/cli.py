"""The `learnlib` command."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError

from learnlib import __version__
from learnlib.config import Settings, config_file, get_settings
from learnlib.db.session import DatabaseSetupError
from learnlib.declared import ensure, ensure_configured
from learnlib.errors import LibraryError
from learnlib.ingest.pipeline import Progress, ingest, reindex
from learnlib.library import Library
from learnlib.sources.base import Source
from learnlib.topics import refresh_if_stale, refresh_topics


class Failed(Exception):
    """Ends the command with a message."""


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    arguments = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if arguments.verbose else logging.WARNING, format="%(levelname)s %(name)s: %(message)s"
    )
    if not arguments.verbose:
        logging.getLogger("learnlib").setLevel(logging.INFO)
    try:
        settings = get_settings()
        if arguments.command == "serve":
            return _serve(settings, arguments)
        return asyncio.run(_run(settings, arguments))
    except ValidationError as error:
        print(f"Problem in the configuration ({config_file()}):", file=sys.stderr)
        for problem in error.errors():
            print(f"  {'.'.join(map(str, problem['loc']))}: {problem['msg']}", file=sys.stderr)
    except (Failed, LibraryError, DatabaseSetupError, ValueError, FileNotFoundError) as error:
        print(f"Error: {error}", file=sys.stderr)
    except (DBAPIError, OSError) as error:
        if arguments.verbose:
            raise
        reason = str(getattr(error, "orig", None) or error).splitlines()[0]
        print(f"Error: the database cannot be used. {reason}", file=sys.stderr)
        print(
            "Check that PostgreSQL is running and that database.url is right, or run `learnlib doctor`.",
            file=sys.stderr,
        )
    except KeyboardInterrupt:
        print("\nStopped. What is already done is kept; run the command again to continue.", file=sys.stderr)
        return 130
    return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="learnlib", description="A question-and-answer library over your own files.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("-v", "--verbose", action="store_true", help="show details, also of errors")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")

    serve = commands.add_parser("serve", help="start the web server")
    serve.add_argument("--host", help="address to listen on (default: from the configuration)")
    serve.add_argument("--port", type=int)

    add = commands.add_parser(
        "ingest",
        help="add or update documents",
        description="Add or update documents. Without arguments, reads every collection that has a `folder` in the "
        "configuration. Only new and changed files are processed, and documents whose file is gone are removed.",
    )
    add.add_argument("folder", nargs="?", type=Path, help="folder with PDF and DOCX files")
    add.add_argument("-c", "--collection", help="name of the collection; created if it does not exist")
    add.add_argument("-l", "--language", help="main language of a new collection, e.g. ne")
    add.add_argument("-s", "--source", help="use another source than a folder, e.g. arxiv")
    add.add_argument(
        "-p", "--param", action="append", default=[], metavar="NAME=VALUE", help="setting for --source; repeatable"
    )

    commands.add_parser("reindex", help="renew the index after changing the embedding model or languages")
    commands.add_parser("doctor", help="check the configuration, database and models")
    return parser


# ---------------------------------------------------------------- serve


def _serve(settings: Settings, arguments: argparse.Namespace) -> int:
    import uvicorn

    from learnlib.api.app import create_app

    # The security rules depend on the address, so what is given here has to be known to the application.
    if arguments.host:
        settings.server.host = arguments.host
    if arguments.port:
        settings.server.port = arguments.port
    server = settings.server
    if not server.is_loopback and server.admin_token is None:
        print(
            "Warning: other computers can reach this server, but there is no admin token, so nobody can add or "
            "delete documents in the browser. Set LEARNLIB_SERVER__ADMIN_TOKEN to allow it.",
            file=sys.stderr,
        )
    app = create_app(settings)
    print(f"{settings.app.name}: http://{'localhost' if server.is_loopback else server.host}:{server.port}")
    uvicorn.run(app, host=server.host, port=server.port, log_level="warning", timeout_graceful_shutdown=5)
    return 0


# ---------------------------------------------------------------- other commands


async def _run(settings: Settings, arguments: argparse.Namespace) -> int:
    library = Library(settings)
    try:
        if arguments.command == "doctor":
            return await _doctor(library)
        await library.db.setup()
        await ensure_configured(library)
        async with library.db.writer_lock() as mine:
            if not mine:
                raise Failed("documents are being added by another command or by the web server. Try again later.")
            if arguments.command == "reindex":
                return await _reindex(library)
            return await _ingest(library, arguments)
    finally:
        await library.close()


async def _ingest(library: Library, arguments: argparse.Namespace) -> int:
    plan: list[tuple[str, Source, dict[str, Any]]] = []
    if arguments.source or arguments.folder:
        name = arguments.source or "folder"
        source = library.sources.get(name)
        if source is None:
            raise Failed(f"there is no source {name!r}. Switched on: {', '.join(library.sources)}")
        if not arguments.collection:
            raise Failed("name the collection with --collection")
        given: dict[str, Any] = {}
        for pair in arguments.param:
            key, separator, value = pair.partition("=")
            if not separator:
                raise Failed(f"--param needs NAME=VALUE, not {pair!r}")
            given[key] = value
        if arguments.folder:
            given["path"] = str(arguments.folder)
        plan.append((arguments.collection, source, source.read_params(given)))
    else:
        folders = [c for c in library.settings.collections if c.folder is not None]
        if not folders:
            raise Failed("name a folder and a --collection, or declare collections with a `folder` in config.yaml")
        if "folder" not in library.sources:
            raise Failed("the folder source is switched off in config.yaml")
        source = library.sources["folder"]
        for collection in folders:
            path = library.settings.resolve(collection.folder)
            plan.append((collection.name, source, source.read_params({"path": str(path)})))
    if arguments.language and arguments.language not in library.languages:
        raise Failed(f"unknown language {arguments.language!r}; choose one of: {', '.join(library.languages)}")

    failed = False
    context = library.source_context()
    for name, source, params in plan:
        print(f"{name}:")
        items = [item async for item in source.items(params, context)]
        if not items:
            print("  no documents found")
        collection_id = await ensure(library, name, language=arguments.language)
        progress = Progress(on_change=_show)
        await ingest(library, collection_id, source.id, items, progress, source.complete_origin(params))
        await refresh_if_stale(library, collection_id)
        _summary(progress)
        failed |= bool(progress.errors)
    return 1 if failed else 0


async def _reindex(library: Library) -> int:
    progress = Progress(on_change=_show)
    await reindex(library, progress)
    print(f"\r\033[K  {progress.done} excerpts renewed" if progress.done else "Nothing to do: the index is current.")
    if progress.done:
        from learnlib.db.models import Collection

        async with library.db.session() as session:
            ids = list(await session.scalars(select(Collection.id)))
        for collection_id in ids:
            await refresh_topics(library, collection_id)
    return 0


async def _doctor(library: Library) -> int:
    from learnlib.health import check

    problem = None
    try:
        await library.db.setup()
    except DatabaseSetupError as error:
        problem = str(error)
    except (DBAPIError, OSError):
        problem = "The database is not answering. Check that PostgreSQL is running and that database.url is right."
    report = await check(library, setup_problem=problem)
    print(f"configuration  {config_file()}")
    print(f"database       {'ok' if report['db'] and not problem else 'PROBLEM'}")
    print(f"model server   {'ok' if report['ollama_ok'] else 'PROBLEM'}")
    print(f"chat model     {report['chat_model']}")
    print(f"embedding      {report['embed_model']}")
    if not report["problems"]:
        try:
            vector = await library.embedder.embed_query("test")
            print(f"test vector    ok, {len(vector)} numbers")
        except LibraryError as error:
            report["problems"].append(error.message)
    for text in report["problems"]:
        print(f"  - {text}")
    return 1 if report["problems"] else 0


async def _show(progress: Progress) -> None:
    if sys.stdout.isatty():
        current = (progress.current or "")[:60]
        print(f"\r\033[K  {progress.done}/{progress.total} {current}", end="", flush=True)


def _summary(progress: Progress) -> None:
    if sys.stdout.isatty():
        print("\r\033[K", end="")
    print(
        f"  {progress.added} added, {progress.updated} updated, {progress.unchanged} unchanged, "
        f"{progress.removed} removed, {len(progress.errors)} failed"
    )
    for title, entries in (("not added", progress.errors), ("note", progress.warnings)):
        for entry in entries:
            print(f"  {title}: {entry['item']}: {entry['message']}")
