"""Regression tests for problems found in code review."""

import asyncio
import socket
import uuid

import docx
import pytest
from sqlalchemy import select, update

from learnlib.db.models import Document, Job
from learnlib.declared import ensure
from learnlib.ingest.jobs import JobRunner
from learnlib.ingest.pipeline import Progress, ingest
from learnlib.parsers.base import Block, ParsedFile, UnreadableFont
from learnlib.sources.base import Item


async def test_a_network_server_only_answers_to_its_own_addresses(make_client):
    client = await make_client(address="192.168.1.20", host="192.168.1.5:8000", server={"host": "0.0.0.0"})
    assert (await client.get("/api/config")).status_code == 200
    for name in ("localhost:8000", "[fe80::1]:8000"):
        assert (await client.get("/api/config", headers={"Host": name})).status_code == 200
    own = socket.gethostname().lower()
    for name in (own, f"{own.partition('.')[0]}.local:8000"):
        assert (await client.get("/api/config", headers={"Host": name})).status_code == 200
    for name in ("evil.example:8000", "192.168.1.5.evil.example", "[evil.example]", ""):
        assert (await client.get("/api/profiles", headers={"Host": name})).status_code == 403


async def test_named_hosts_replace_the_default(make_client):
    server = {"host": "0.0.0.0", "allowed_hosts": ["library.lan"]}
    client = await make_client(address="192.168.1.20", host="library.lan:8000", server=server)
    assert (await client.get("/api/config")).status_code == 200
    assert (await client.get("/api/config", headers={"Host": "192.168.1.5:8000"})).status_code == 403


async def test_a_proxy_that_names_the_original_host_may_write(client):
    headers = {"Origin": "http://localhost:3000", "X-Forwarded-Host": "localhost:3000"}
    assert (await client.post("/api/collections", json={"name": "x"}, headers=headers)).status_code == 201
    other = {"Origin": "https://evil.example", "X-Forwarded-Host": "localhost:3000"}
    assert (await client.post("/api/collections", json={"name": "y"}, headers=other)).status_code == 403
    # A page that renamed itself to the proxy's address: both headers agree, but the name is not ours.
    rebound = {"Origin": "http://evil.example:3000", "X-Forwarded-Host": "evil.example:3000"}
    assert (await client.post("/api/collections", json={"name": "y"}, headers=rebound)).status_code == 403


async def test_a_browser_does_not_let_other_sites_name_the_original_host(make_client):
    ask = {
        "Origin": "https://evil.example",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "x-forwarded-host",
    }
    for server in ({}, {"cors_origins": ["https://friend.example"]}):
        client = await make_client(server=server)
        for origin in ("https://evil.example", "https://friend.example"):
            answer = await client.options("/api/collections", headers={**ask, "Origin": origin})
            assert answer.status_code >= 400
            assert "x-forwarded-host" not in answer.headers.get("access-control-allow-headers", "").lower()


async def test_a_later_upload_with_the_same_name_keeps_the_earlier_document(client, make_docx, tmp_path):
    collection_id = await client.collection()
    one = make_docx("notes.docx", "Chapter one is about rocks.", folder=tmp_path / "a")
    two = make_docx("notes.docx", "Chapter two is about rivers.", folder=tmp_path / "b")
    assert (await client.upload(collection_id, one))["added"] == 1
    assert (await client.upload(collection_id, two))["added"] == 1
    assert (await client.upload(collection_id, one))["unchanged"] == 1
    documents = (await client.get(f"/api/collections/{collection_id}/documents")).json()["documents"]
    assert [d["filename"] for d in documents] == ["notes.docx", "notes.docx"]


async def test_an_upload_stored_under_its_name_alone_is_recognised(client, make_docx):
    """Earlier versions did not have the content in the key."""
    collection_id = await client.collection()
    path = make_docx("notes.docx", "Chapter one is about rocks.")
    await client.upload(collection_id, path)
    library = client.app.state.library
    async with library.db.session.begin() as session:
        await session.execute(update(Document).values(external_id="notes.docx", fingerprint="old"))
    job = await client.upload(collection_id, path)
    assert (job["updated"], job["added"], job["warnings"]) == (1, 0, [])


async def test_a_streamed_body_over_the_limit_is_too_large(client):
    async def body():
        yield b'{"query":"'
        for _ in range(30):
            yield b"x" * 100_000
        yield b'"}'

    response = await client.post("/api/search", content=body(), headers={"content-type": "application/json"})
    assert (response.status_code, response.json()["code"]) == (413, "too_large")


def paper(text: str, incomplete: bool) -> Item:
    async def content_hash() -> str:
        return "same-version"

    async def load() -> ParsedFile:
        return ParsedFile(blocks=[Block(text)], incomplete=incomplete)

    return Item(external_id="1", label="paper", content_hash=content_hash, load=load, title="Paper")


async def test_an_incomplete_document_is_fetched_again(library):
    collection_id = await ensure(library, "Papers")

    async def add(item: Item) -> Progress:
        progress = Progress()
        await ingest(library, collection_id, "arxiv", [item], progress)
        return progress

    assert (await add(paper("Only the abstract.", True))).added == 1
    assert (await add(paper("Only the abstract.", True))).unchanged == 1
    assert (await add(paper("The whole paper about rivers.", False))).updated == 1
    assert (await add(paper("The whole paper about rivers.", False))).unchanged == 1
    # A later failure must not replace the full text with the abstract.
    library.settings.ingest.chunk_tokens += 1
    assert (await add(paper("Only the abstract.", True))).unchanged == 1
    async with library.db.session() as session:
        assert "whole paper" in await session.scalar(select(Document.excerpt))


async def test_a_font_added_to_the_refused_list_takes_the_garbled_text_out(library, tmp_path):
    root = tmp_path / "books"
    root.mkdir()
    document = docx.Document()
    document.add_paragraph().add_run("Words typed in an unusual font about rivers.").font.name = "Odd Font"
    document.save(root / "odd.docx")
    collection_id = await ensure(library, "Books")
    source = library.sources["folder"]
    params = {"path": str(root)}

    async def read() -> Progress:
        progress = Progress()
        items = [i async for i in source.items(params, library.source_context())]
        await ingest(library, collection_id, "folder", items, progress, source.complete_origin(params))
        return progress

    assert (await read()).added == 1
    library.settings.ingest.legacy_fonts.append("Odd Font")
    progress = await read()
    assert progress.removed == 1 and "old Nepali font" in progress.errors[0]["message"]
    async with library.db.session() as session:
        assert await session.scalar(select(Document.id)) is None


@pytest.mark.parametrize("settings_changed", [False, True])
async def test_a_file_replaced_by_one_in_a_refused_font(library, settings_changed):
    collection_id = await ensure(library, "Books")

    def book(version: str, refused: bool) -> Item:
        async def content_hash() -> str:
            return version

        async def load() -> ParsedFile:
            if refused:
                raise UnreadableFont("refused")
            return ParsedFile(blocks=[Block("Good text about rivers.")])

        return Item(external_id="a.docx", label="a.docx", content_hash=content_hash, load=load)

    await ingest(library, collection_id, "folder", [book("one", False)], Progress())
    if settings_changed:
        library.settings.ingest.legacy_fonts.append("Odd Font")
    progress = Progress()
    await ingest(library, collection_id, "folder", [book("two", True)], progress)
    # What was accepted under the present settings is real text, so it is kept.
    assert progress.removed == int(settings_changed) and len(progress.errors) == 1


async def test_stopping_leaves_the_jobs_of_another_process_alone(library):
    collection_id = await ensure(library, "Books")
    busy, other = JobRunner(library), JobRunner(library)
    await busy.start()
    await other.start()

    async def work(_: Progress) -> None:
        await asyncio.Event().wait()

    async def status() -> str:
        async with library.db.session() as session:
            return await session.scalar(select(Job.status).where(Job.id == job_id))

    try:
        job_id = await busy.submit("upload", uuid.UUID(str(collection_id)), work)
        await asyncio.sleep(0.3)
        await other.stop()
        assert await status() == "running"
    finally:
        await busy.stop()  # a runner left behind would keep the test program from ending
    assert await status() == "failed"  # its own job is still marked


async def test_stopping_ends_although_the_database_connection_breaks(library):
    collection_id = await ensure(library, "Books")
    runner = JobRunner(library)
    await runner.start()

    async def work(_: Progress) -> None:
        try:
            await asyncio.Event().wait()
        finally:
            raise ConnectionResetError  # hides the cancellation, as releasing a broken connection does

    await runner.submit("upload", uuid.UUID(str(collection_id)), work)
    await asyncio.sleep(0.3)
    async with asyncio.timeout(5):
        await runner.stop()
