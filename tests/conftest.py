from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

os.environ["LEARNLIB_CONFIG"] = str(Path(__file__).parent / "config.yaml")
for _name in [n for n in os.environ if n.startswith("LEARNLIB_") and n not in ("LEARNLIB_CONFIG",)]:
    if _name != "LEARNLIB_TEST_DATABASE_URL":
        del os.environ[_name]

from learnlib.config import Settings  # noqa: E402  (after the environment is prepared)
from learnlib.library import Library  # noqa: E402
from tests.fake_ollama import FakeOllama  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
CORPUS = Path(__file__).parents[1] / "eval_rag" / "corpus"


@pytest.fixture
def make_docx(tmp_path: Path) -> Callable[..., Path]:
    import docx

    def make(name: str, *paragraphs: str, folder: Path | None = None, title: str = "") -> Path:
        document = docx.Document()
        document.core_properties.title = title
        for paragraph in paragraphs:
            if paragraph.startswith("# "):
                document.add_heading(paragraph[2:], level=1)
            else:
                document.add_paragraph(paragraph)
        path = (folder or tmp_path) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        document.save(str(path))
        return path

    return make


@pytest.fixture(scope="session")
async def database_url() -> AsyncIterator[str]:
    """A new, empty database on the test server, removed afterwards. The one in the URL is not touched."""
    base = os.environ.get("LEARNLIB_TEST_DATABASE_URL")
    if not base:
        pytest.skip("LEARNLIB_TEST_DATABASE_URL is not set")
    name = f"learnlib_test_{uuid.uuid4().hex[:12]}"
    admin = create_async_engine(base.replace("postgresql://", "postgresql+asyncpg://"), isolation_level="AUTOCOMMIT")
    async with admin.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    yield f"{base.rsplit('/', 1)[0]}/{name}"
    async with admin.connect() as conn:
        await conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    await admin.dispose()


@pytest.fixture
def ollama() -> FakeOllama:
    return FakeOllama()


@pytest.fixture
def settings_for(tmp_path: Path) -> Callable[..., Settings]:
    def make(**sections: dict[str, Any]) -> Settings:
        settings = Settings()
        settings.ingest.temp_dir = tmp_path / "tmp"
        settings.server.static_dir = tmp_path / "no-web"
        for section, values in sections.items():
            for key, value in values.items():
                setattr(getattr(settings, section), key, value)
        return settings

    return make


@pytest.fixture
async def make_library(
    settings_for: Callable[..., Settings], ollama: FakeOllama, database_url: str
) -> AsyncIterator[Callable[..., Any]]:
    """Libraries on an empty database, with a fake model server."""
    made: list[Library] = []
    from learnlib.db.models import SCHEMA

    cleaner = create_async_engine(database_url.replace("postgresql://", "postgresql+asyncpg://"))
    async with cleaner.begin() as conn:
        await conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
    await cleaner.dispose()

    async def make(**sections: dict[str, Any]) -> Library:
        sections.setdefault("database", {})["url"] = database_url
        library = Library(settings_for(**sections))
        ollama.attach(library)
        await library.db.setup()
        made.append(library)
        return library

    yield make
    for library in made:
        await library.close()


@pytest.fixture
async def library(make_library: Callable[..., Any]) -> Library:
    return await make_library()


class Client(httpx.AsyncClient):
    """Talks to the application directly; adds helpers for the common steps."""

    async def collection(self, name: str = "Science", **more: Any) -> str:
        response = await self.post("/api/collections", json={"name": name, **more})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    async def wait(self, job_id: str) -> dict[str, Any]:
        import asyncio

        for _ in range(600):
            job = (await self.get(f"/api/jobs/{job_id}")).json()
            if job["status"] in ("done", "failed"):
                return job
            await asyncio.sleep(0.05)
        raise AssertionError(f"the job did not finish: {job}")

    async def upload(self, collection_id: str, *paths: Path) -> dict[str, Any]:
        response = await self.post(
            f"/api/collections/{collection_id}/upload", files=[("files", (p.name, p.read_bytes())) for p in paths]
        )
        assert response.status_code == 202, response.text
        return await self.wait(response.json()["job_id"])

    async def ask(self, question: str, headers: dict[str, str] | None = None, **more: Any) -> list[tuple[str, Any]]:
        response = await self.post("/api/ask", json={"question": question, **more}, headers=headers or {})
        assert response.status_code == 200, response.text
        return parse_events(response.text)


def parse_events(body: str) -> list[tuple[str, Any]]:
    import json

    events = []
    for block in body.split("\n\n"):
        lines = [line for line in block.split("\n") if line and not line.startswith(":")]
        if lines:
            assert lines[0].startswith("event: ") and lines[1].startswith("data: ") and len(lines) == 2
            events.append((lines[0][7:], json.loads(lines[1][6:])))
    return events


@pytest.fixture
async def make_client(make_library: Callable[..., Any], ollama: FakeOllama) -> AsyncIterator[Callable[..., Any]]:
    from learnlib.api.app import create_app

    running: list[Any] = []

    async def make(address: str = "127.0.0.1", host: str = "localhost:8000", **sections: Any) -> Client:
        prepared = await make_library(**sections)
        app = create_app(prepared.settings)
        ollama.attach(app.state.library)
        context = app.router.lifespan_context(app)
        await context.__aenter__()
        transport = httpx.ASGITransport(app=app, client=(address, 5000), raise_app_exceptions=False)
        client = Client(transport=transport, base_url=f"http://{host}")
        client.app = app  # type: ignore[attr-defined]
        running.append((client, context))
        return client

    yield make
    for client, context in running:
        await client.aclose()
        await context.__aexit__(None, None, None)


@pytest.fixture
async def client(make_client: Callable[..., Any]) -> Client:
    return await make_client()


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if "database_url" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.integration)
