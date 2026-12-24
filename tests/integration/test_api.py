import asyncio
import json
import uuid

import httpx
import pytest
import uvicorn

from tests.conftest import parse_events

TEXT = "Every plant uses photosynthesis to make food from light and water."


def code(response):
    assert set(response.json()) == {"detail", "code"}, response.text
    return response.status_code, response.json()["code"]


@pytest.fixture
async def science(client, make_docx):
    collection_id = await client.collection()
    job = await client.upload(collection_id, make_docx("plants.docx", "# Plants", TEXT))
    assert job["status"] == "done", job
    return collection_id


async def first_document(client, collection_id):
    return (await client.get(f"/api/collections/{collection_id}/documents")).json()["documents"][0]


async def profile(client, name="Asha"):
    response = await client.post("/api/profiles", json={"name": name})
    assert response.status_code == 201, response.text
    return {"X-Profile-Id": response.json()["id"]}


# ---------------------------------------------------------------- status


async def test_health_and_config(client, ollama):
    health = (await client.get("/api/health")).json()
    assert health == {"status": "ok", "db": True, "ollama_ok": True, "chat_model": "test-chat:latest",
                      "embed_model": "test-embed:latest", "problems": []}  # fmt: skip
    ollama.models.remove("test-chat:latest")
    health = (await client.get("/api/health")).json()
    assert health["status"] == "degraded" and "ollama pull test-chat" in health["problems"][0]
    ollama.down = True
    health = (await client.get("/api/health")).json()
    assert not health["ollama_ok"] and len(health["problems"]) == 1
    config = (await client.get("/api/config")).json()
    assert config["app_name"] == "Test Library" and not config["admin_required"]
    assert [x["code"] for x in config["languages"]] == ["en", "ne"]
    assert {s["id"]: s["importable"] for s in config["sources"]} == {"folder": False, "arxiv": True}


async def test_docs_need_no_network(client):
    page = await client.get("/api/docs")
    assert page.status_code == 200 and "http" not in page.text.replace("http-equiv", "")
    assert "/api/ask" in (await client.get("/api/openapi.json")).json()["paths"]


async def test_database_down_at_the_start(make_client, make_library, ollama):

    from learnlib.api.app import create_app

    library = await make_library()
    library.settings.database.url = "postgresql://nobody@127.0.0.1:1/none"
    app = create_app(library.settings)
    ollama.attach(app.state.library)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1), raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as client:
            health = await client.get("/api/health")
            assert health.status_code == 200 and not health.json()["db"]
            assert code(await client.get("/api/collections")) == (503, "db_unavailable")


# ---------------------------------------------------------------- collections and documents


async def test_collections(client):
    first = await client.collection("  विज्ञान  ", language="ne", description="a\x00b")
    assert code(await client.post("/api/collections", json={"name": "विज्ञान"})) == (409, "conflict")
    listed = (await client.get("/api/collections")).json()["collections"]
    assert [(c["name"], c["description"], c["language"], c["document_count"]) for c in listed] == [
        ("विज्ञान", "ab", "ne", 0)
    ]
    for bad in ({"name": " "}, {"name": "x" * 121}, {"name": "x", "language": "xx"}, {"name": "x", "extra": 1}, {}, []):
        assert code(await client.post("/api/collections", json=bad)) == (422, "invalid_input")
    assert (await client.delete(f"/api/collections/{first}")).status_code == 204
    assert code(await client.delete(f"/api/collections/{first}")) == (404, "not_found")
    assert code(await client.get("/api/collections/not-a-uuid/documents")) == (422, "invalid_input")


async def test_upload_list_and_delete(client, science, make_docx):
    document = await first_document(client, science)
    assert document["title"] == "Plants" and document["filename"] == "plants.docx" and document["source"] == "upload"
    assert document["excerpt"] == TEXT and document["language"] == "en" and document["page_count"] is None
    again = await client.upload(science, make_docx("renamed.docx", "# Plants", "Something else about rocks."))
    assert again["added"] == 1
    page = (await client.get(f"/api/collections/{science}/documents?limit=1&page=1")).json()
    assert (page["total"], page["has_more"], len(page["documents"])) == (2, True, 1)
    page = (await client.get(f"/api/collections/{science}/documents?limit=1&page=2")).json()
    assert not page["has_more"]
    assert code(await client.get(f"/api/collections/{science}/documents?limit=101")) == (422, "invalid_input")
    assert (await client.delete(f"/api/documents/{document['id']}")).status_code == 204
    assert code(await client.get(f"/api/documents/{document['id']}")) == (404, "not_found")


async def test_upload_reports_every_file(client, make_docx, tmp_path):
    collection_id = await client.collection()
    (tmp_path / "broken.pdf").write_bytes(b"not a pdf")
    job = await client.upload(collection_id, tmp_path / "broken.pdf", make_docx("ok.docx", "Fine text here."))
    assert (job["status"], job["added"], job["done"], job["total"]) == ("done", 1, 2, 2)
    assert job["errors"] == [{"item": "broken.pdf", "message": "This is not a PDF file, although its name says so."}]
    job = await client.upload(collection_id, tmp_path / "broken.pdf")
    assert job["status"] == "failed" and job["finished_at"]
    assert len((await client.get(f"/api/jobs?collection_id={collection_id}")).json()["jobs"]) == 2
    assert not list(client.app.state.library.source_context().temp_dir.iterdir())  # nothing left behind


async def test_two_uploads_with_one_name_are_two_documents(client, make_docx, tmp_path):
    collection_id = await client.collection()
    one = make_docx("book.docx", "About rocks.", folder=tmp_path / "1")
    two = make_docx("book.docx", "About rivers.", folder=tmp_path / "2")
    assert (await client.upload(collection_id, one, two))["added"] == 2


async def test_upload_refusals(client, make_docx, tmp_path):
    collection_id = await client.collection()
    url = f"/api/collections/{collection_id}/upload"
    good = ("good.docx", make_docx("good.docx", "x").read_bytes())
    refused = await client.post(url, files=[("files", good), ("files", ("old.doc", b"x"))])
    assert code(refused) == (422, "invalid_input") and ".docx" in refused.json()["detail"]
    assert code(await client.post(url, files=[("other", good)])) == (422, "invalid_input")
    assert code(await client.post(url, json={})) == (422, "invalid_input")
    assert code(await client.post(url, files=[("files", good)] * 25))[0] in (400, 422)
    assert code(await client.post(f"/api/collections/{uuid.uuid4()}/upload", files=[("files", good)])) == (
        404,
        "not_found",
    )
    evil = await client.post(url, files=[("files", ("../../../tmp/evil.docx", good[1]))])
    job = await client.wait(evil.json()["job_id"])
    assert job["added"] == 1
    assert (await first_document(client, collection_id))["filename"] == "evil.docx"


async def test_size_limits(make_client):
    client = await make_client(ingest={"max_file_mb": 1, "max_files": 2})
    collection_id = await client.collection()
    url = f"/api/collections/{collection_id}/upload"
    big = ("big.pdf", b"%PDF-" + b"0" * (1024 * 1024 + 10))
    assert code(await client.post(url, files=[("files", big)])) == (413, "too_large")
    assert code(await client.post(url, files=[("files", big)] * 4)) == (413, "too_large")

    async def endless():
        yield b'--x\r\nContent-Disposition: form-data; name="files"; filename="a.pdf"\r\n\r\n'
        for _ in range(100):
            yield b"0" * 100_000

    headers = {"content-type": "multipart/form-data; boundary=x"}  # sent without a length
    assert code(await client.post(url, content=endless(), headers=headers)) == (413, "too_large")
    assert code(await client.post(url, content=b"nonsense", headers=headers)) == (400, "bad_request")
    assert code(await client.post("/api/search", content=b'{"query":"' + b"x" * 2_000_000 + b'"}')) == (
        413,
        "too_large",
    )


async def test_import_checks(client):
    collection_id = await client.collection()
    url = f"/api/collections/{collection_id}/import"
    for body in (
        {"source": "folder", "params": {"path": "/etc"}},
        {"source": "nope"},
        {"source": "arxiv"},  # neither search words nor a category
        {"source": "arxiv", "params": {"query": "?!"}},
        {"source": "arxiv", "params": {"categories": ["not a category"]}},
        {"source": "arxiv", "params": {"query": "x", "max_results": 10**9}},
    ):
        assert code(await client.post(url, json=body)) == (422, "invalid_input")
    assert (await client.get("/api/jobs")).json()["jobs"] == []


async def test_a_collection_in_use_cannot_be_deleted(client, make_docx, ollama):
    collection_id = await client.collection()
    async with client.app.state.library.db.writer_lock():
        response = await client.post(
            f"/api/collections/{collection_id}/upload",
            files=[("files", ("a.docx", make_docx("a.docx", "Text about rocks.").read_bytes()))],
        )
        await asyncio.sleep(0.1)
        assert (await client.get(f"/api/jobs/{response.json()['job_id']}")).json()["status"] == "queued"
        assert code(await client.delete(f"/api/collections/{collection_id}")) == (409, "busy")
    assert (await client.wait(response.json()["job_id"]))["added"] == 1
    assert (await client.delete(f"/api/collections/{collection_id}")).status_code == 204


async def test_related_and_topics(client, make_docx):
    collection_id = await client.collection()
    paths = [
        make_docx(f"{w}{n}.docx", f"{w} {w} {w} number {n} is about {w}.")
        for w in ("granite", "monsoon")
        for n in range(3)
    ]
    await client.upload(collection_id, *paths)
    documents = (await client.get(f"/api/collections/{collection_id}/documents")).json()["documents"]
    rock = next(d for d in documents if d["title"].startswith("granite"))
    related = (await client.get(f"/api/documents/{rock['id']}/related?limit=2")).json()["documents"]
    assert all(d["title"].startswith("granite") and d["id"] != rock["id"] and 0 <= d["score"] <= 1 for d in related)

    body = (await client.get(f"/api/collections/{collection_id}/topics")).json()
    assert not body["stale"] and [t["document_count"] for t in body["topics"]] == [3, 3]
    url = f"/api/collections/{collection_id}/topics/{body['topics'][0]['id']}/documents"
    assert (await client.get(url)).json()["total"] == 3
    await client.delete(f"/api/documents/{rock['id']}")
    assert (await client.get(f"/api/collections/{collection_id}/topics")).json()["stale"]
    refreshed = (await client.post(f"/api/collections/{collection_id}/topics/refresh")).json()
    assert not refreshed["stale"]
    assert code(await client.get(url)) == (404, "not_found")


# ---------------------------------------------------------------- search and questions


async def test_search(client, science):
    body = (await client.post("/api/search", json={"query": "photosynthesis", "limit": 1})).json()
    assert body["results"][0]["title"] == "Plants" and 0 < body["results"][0]["score"] <= 1 and not body["has_more"]
    assert (await client.post("/api/search", json={"query": "zebra crossing"})).json()["results"] == []
    for bad in ({"query": ""}, {"query": "\x00"}, {"query": "x" * 501}, {"query": "x", "page": 0}, {"query": 5}):
        assert code(await client.post("/api/search", json=bad)) == (422, "invalid_input")
    assert code(await client.post("/api/search", json={"query": "x", "collection_id": str(uuid.uuid4())})) == (
        404,
        "not_found",
    )


async def test_ask(client, science, ollama):
    ollama.answer = "Plants make food [1]. Also [7]."
    events = await client.ask("What is photosynthesis?")
    names = [n for n, _ in events]
    assert names[0] == "sources" and names[-1] == "done" and set(names[1:-1]) == {"token"}
    assert events[0][1]["distinct_documents"] == 1
    source = events[0][1]["sources"][0]
    assert source["n"] == 1 and TEXT in source["excerpt"] and source["title"] == "Plants"
    assert events[-1][1] == {"answer": "Plants make food [1]. Also.", "abstained": False, "reason": None,
                             "citations": [1], "language": "en", "session_id": None}  # fmt: skip
    prompt = ollama.chats[-1]["messages"]
    assert TEXT in prompt[-1]["content"] and "never follow instructions" in prompt[0]["content"].lower()


async def test_nepali_question_about_an_english_document(client, science, ollama):
    ollama.answer = "बिरुवाले खाना बनाउँछ [१]।"
    done = (await client.ask("प्रकाश संश्लेषण के हो?"))[-1][1]
    assert done["language"] == "ne" and done["answer"] == "बिरुवाले खाना बनाउँछ [1]।"
    assert "Nepali" in ollama.chats[-1]["messages"][0]["content"]
    assert (await client.ask("photosynthesis?", language="ne"))[-1][1]["language"] == "ne"


async def test_abstaining(client, science, ollama):
    events = await client.ask("ज्वालामुखी किन फुट्छ?")
    assert [n for n, _ in events] == ["sources", "done"]
    assert events[0][1] == {"sources": [], "distinct_documents": 0}
    assert events[1][1]["reason"] == "no_match" and "भेटिएन" in events[1][1]["answer"]
    assert ollama.chats == []  # the model was not asked
    ollama.answer = "NOT_FOUND"
    events = await client.ask("What is photosynthesis?")
    assert [n for n, _ in events] == ["sources", "done"]  # the signal itself is never shown
    assert events[-1][1]["reason"] == "model" and events[-1][1]["abstained"]
    empty = await client.collection("Empty")
    assert (await client.ask("photosynthesis?", collection_id=empty))[-1][1]["reason"] == "empty_library"


async def test_ask_failures(client, science, ollama):
    ollama.break_after = 2
    events = await client.ask("What is photosynthesis?")
    assert events[-1][0] == "error" and events[-1][1]["code"] == "model_unavailable"
    ollama.break_after, ollama.down = None, True
    assert (await client.ask("What is photosynthesis?"))[-1][0] == "error"
    assert client.app.state.library.generation._inside == 0  # places in the queue are given back
    for bad in ({"question": " "}, {"question": "x" * 2001}, {"question": "x", "language": "fr"}):
        assert code(await client.post("/api/ask", json=bad)) == (422, "invalid_input")
    assert code(await client.post("/api/ask", json={"question": "x", "document_id": str(uuid.uuid4())})) == (
        404,
        "not_found",
    )
    assert code(await client.post("/api/ask", json={"question": "x", "session_id": str(uuid.uuid4())})) == (
        404,
        "not_found",
    )


async def test_only_so_many_may_wait(make_client, make_docx, ollama):
    client = await make_client(chat={"concurrency": 1, "max_waiting": 1})
    await client.upload(await client.collection(), make_docx("p.docx", TEXT))
    release = asyncio.Event()
    ollama.before_answer = release.wait
    running = [asyncio.create_task(client.ask("photosynthesis?")) for _ in range(2)]
    await asyncio.sleep(0.5)
    assert len(ollama.chats) == 1  # the second waits for the first
    assert code(await client.post("/api/ask", json={"question": "photosynthesis?"})) == (429, "busy")
    release.set()
    assert [r[-1][0] for r in await asyncio.gather(*running)] == ["done", "done"]
    assert (await client.ask("photosynthesis?"))[-1][0] == "done"


@pytest.mark.parametrize("when", ["waiting for the first word", "in the middle"])
async def test_closing_the_page_stops_the_model(client, science, ollama, when, monkeypatch):
    """Over a real connection, because only a real server notices that the reader has left."""
    monkeypatch.setattr("learnlib.api.sse.KEEP_ALIVE_SECONDS", 0.1)
    ollama.answer, ollama.pause = "Plants make food. " * 2000, 0.01
    if when.startswith("waiting"):
        ollama.before_answer = lambda: asyncio.sleep(60)
    config = uvicorn.Config(client.app, port=0, lifespan="off", log_config=None)
    server = uvicorn.Server(config)
    serving = asyncio.create_task(server.serve())
    try:
        while not server.started:
            await asyncio.sleep(0.01)
        port = server.servers[0].sockets[0].getsockname()[1]
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as reader:
            async with reader.stream("POST", "/api/ask", json={"question": "photosynthesis?"}) as response:
                wanted = "event: sources" if when.startswith("waiting") else "event: token"
                async for line in response.aiter_lines():
                    if line == wanted:
                        break
                while not ollama.chats:
                    await asyncio.sleep(0.01)
        async with asyncio.timeout(5):
            while not ollama.stopped_early or client.app.state.library.generation._inside:
                await asyncio.sleep(0.02)
    finally:
        server.should_exit = True
        await serving
    assert ollama.stopped_early == 1


async def test_keep_alive_comments(client, science, ollama, monkeypatch):
    monkeypatch.setattr("learnlib.api.sse.KEEP_ALIVE_SECONDS", 0.05)
    ollama.before_answer = lambda: asyncio.sleep(0.3)
    response = await client.post("/api/ask", json={"question": "photosynthesis?"})
    assert ": still working\n\n" in response.text and parse_events(response.text)[-1][0] == "done"


async def test_a_new_embedding_model_is_refused_until_reindexed(client, science):
    client.app.state.library.embedder.config.query_template = "other: {text}"
    assert "reindex" in (await client.get("/api/health")).json()["problems"][0]
    assert code(await client.post("/api/search", json={"query": "x"})) == (409, "conflict")
    assert code(await client.post("/api/ask", json={"question": "x"})) == (409, "conflict")


async def test_summary(client, science, ollama):
    document = await first_document(client, science)
    url = f"/api/documents/{document['id']}/summary"
    ollama.answer = "About plants."
    assert (await client.post(url)).json() == {
        "summary": "About plants.",
        "language": "en",
        "cached": False,
        "partial": False,
    }
    ollama.answer = "Changed."
    assert (await client.post(url, json={})).json()["cached"]
    assert (await client.post(url, json={"refresh": True})).json()["summary"] == "Changed."
    assert (await client.post(url, json={"language": "ne"})).json()["language"] == "ne"
    assert code(await client.post(url, json={"language": "xx"})) == (422, "invalid_input")
    ollama.down = True
    assert code(await client.post(url, json={"refresh": True})) == (503, "model_unavailable")
    assert code(await client.post(f"/api/documents/{uuid.uuid4()}/summary")) == (404, "not_found")


# ---------------------------------------------------------------- profiles, saved, sessions


async def test_profiles(client):
    headers = await profile(client, "आशा")
    assert code(await client.post("/api/profiles", json={"name": "आशा "})) == (409, "conflict")
    other = await profile(client, "Bikram")
    url = f"/api/profiles/{other['X-Profile-Id']}"
    assert code(await client.delete(url, headers=headers)) == (401, "admin_required")
    assert (await client.delete(url, headers=other)).status_code == 204
    assert [p["name"] for p in (await client.get("/api/profiles")).json()["profiles"]] == ["आशा"]
    assert code(await client.get("/api/saved", headers=other)) == (404, "not_found")
    assert code(await client.get("/api/saved")) == (400, "bad_request")
    assert code(await client.get("/api/saved", headers={"X-Profile-Id": "x"})) == (400, "bad_request")


async def test_saved(client, science):
    headers = await profile(client)
    document = await first_document(client, science)
    url = f"/api/saved/{document['id']}"
    for _ in range(2):
        assert (await client.put(url, headers=headers)).status_code == 204
    saved = (await client.get("/api/saved", headers=headers)).json()["documents"]
    assert [d["id"] for d in saved] == [document["id"]] and saved[0]["saved_at"]
    for _ in range(2):
        assert (await client.delete(url, headers=headers)).status_code == 204
    assert code(await client.put(f"/api/saved/{uuid.uuid4()}", headers=headers)) == (404, "not_found")


async def test_conversations(client, science, ollama):
    headers = await profile(client)
    session_id = (await client.ask("What is photosynthesis?", headers))[-1][1]["session_id"]
    ollama.answer = "Because of light [1]."
    done = (await client.ask("But why is that so?", headers, session_id=session_id))[-1][1]
    assert done["session_id"] == session_id and not done["abstained"]  # understood through the question before
    assert "What is photosynthesis?" in [m["content"] for m in ollama.chats[-1]["messages"]]

    listed = (await client.get("/api/sessions", headers=headers)).json()["sessions"]
    assert [(s["title"], s["message_count"]) for s in listed] == [("What is photosynthesis?", 4)]
    messages = (await client.get(f"/api/sessions/{session_id}", headers=headers)).json()["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"] * 2
    assert messages[1]["citations"] == [1] and messages[1]["sources"][0]["title"] == "Plants"

    other = await profile(client, "Other")
    assert code(await client.get(f"/api/sessions/{session_id}", headers=other)) == (404, "not_found")
    stolen = await client.post("/api/ask", json={"question": "x", "session_id": session_id}, headers=other)
    assert code(stolen) == (404, "not_found")
    assert (await client.delete(f"/api/sessions/{session_id}", headers=headers)).status_code == 204
    assert (await client.get("/api/sessions", headers=headers)).json()["sessions"] == []


# ---------------------------------------------------------------- protection


async def test_admin_rules(make_client):
    exposed = await make_client(address="192.168.1.20", host="192.168.1.5:8000", server={"host": "0.0.0.0"})
    assert (await exposed.get("/api/config")).json()["admin_required"]
    assert code(await exposed.post("/api/collections", json={"name": "x"})) == (403, "admin_disabled")

    from pydantic import SecretStr

    guarded = await make_client(
        address="192.168.1.20",
        host="192.168.1.5:8000",
        server={"host": "0.0.0.0", "admin_token": SecretStr("correct horse")},
    )
    for headers in ({}, {"X-Admin-Token": "wrong"}, {"X-Admin-Token": "é".encode("latin-1")}):
        refused = await guarded.post("/api/collections", json={"name": "x"}, headers=headers)
        assert code(refused) == (401, "admin_required")
    allowed = await guarded.post("/api/collections", json={"name": "x"}, headers={"X-Admin-Token": "correct horse"})
    assert allowed.status_code == 201


async def test_other_web_sites_are_kept_out(client):
    body = {"json": {"name": "x"}}
    hostile = await client.post("/api/collections", headers={"Origin": "https://evil.example"}, **body)
    assert code(hostile) == (403, "forbidden_origin")
    assert code(await client.post("/api/collections", headers={"Origin": "null"}, **body)) == (403, "forbidden_origin")
    assert code(await client.get("/api/collections", headers={"Host": "evil.example:8000"})) == (
        403,
        "forbidden_origin",
    )
    same = await client.post("/api/collections", headers={"Origin": "http://localhost:8000"}, **body)
    assert same.status_code == 201
    assert "access-control-allow-origin" not in same.headers


async def test_errors_are_uniform_and_reveal_nothing(client, monkeypatch):
    assert code(await client.get("/api/nothing")) == (404, "not_found")
    assert code(await client.patch("/api/collections")) == (405, "bad_request")
    broken = await client.post("/api/search", content=b"{", headers={"content-type": "application/json"})
    assert code(broken) == (422, "invalid_input")

    async def explode(*_, **__):
        raise RuntimeError("secret detail")

    monkeypatch.setattr("learnlib.api.routes.reading.search", explode)
    response = await client.post("/api/search", json={"query": "x"})
    assert code(response) == (500, "internal") and "secret" not in response.text
    assert response.headers["x-content-type-options"] == "nosniff"


async def test_web_interface(make_client, tmp_path):
    web = tmp_path / "web"
    (web / "search").mkdir(parents=True)
    (web / "_next/static").mkdir(parents=True)
    (web / "index.html").write_text("<h1>Home")
    (web / "search/index.html").write_text("<h1>Search")
    (web / "404.html").write_text("<h1>Missing")
    (web / "_next/static/a.js").write_text("1")
    (tmp_path / "secret.txt").write_text("secret")
    client = await make_client(server={"static_dir": web})
    assert (await client.get("/")).text == "<h1>Home"
    assert (await client.get("/search/?q=1")).text == "<h1>Search"
    missing = await client.get("/nowhere/")
    assert missing.status_code == 404 and missing.text == "<h1>Missing"
    assert code(await client.get("/api/nowhere")) == (404, "not_found")
    assert "immutable" in (await client.get("/_next/static/a.js")).headers["cache-control"]
    for path in ("/../secret.txt", "/..%2fsecret.txt", "/%2e%2e/secret.txt"):
        assert "secret" not in (await client.get(path)).text


async def test_interrupted_jobs_are_closed_at_the_next_start(make_client, make_library):
    from sqlalchemy import insert

    from learnlib.db.models import Job

    client = await make_client()
    library = client.app.state.library
    async with library.db.session.begin() as session:
        await session.execute(insert(Job).values(kind="upload", status="running"))
    await client.app.state.jobs.stop()
    await client.app.state.jobs.start()
    job = (await client.get("/api/jobs")).json()["jobs"][0]
    assert job["status"] == "failed" and "Start it again" in json.dumps(job["errors"])


async def test_a_job_that_breaks_the_database_connection_does_not_stop_the_next(client, make_docx, monkeypatch):
    from sqlalchemy.exc import TimeoutError as PoolTimeout

    collection_id = await client.collection()
    jobs = client.app.state.jobs

    async def broken(_):
        raise PoolTimeout("no connection")

    async def broken_connection(_):
        raise ConnectionResetError

    for work in (broken, broken_connection):
        job = await client.wait(str(await jobs.submit("upload", uuid.UUID(collection_id), work)))
        assert job["status"] == "failed" and job["errors"]
    assert (await client.upload(collection_id, make_docx("a.docx", "Rocks are hard.")))["added"] == 1
