import shutil

import pytest
from sqlalchemy import func, select

from learnlib.db.models import Chunk, Collection, Document
from learnlib.declared import ensure
from learnlib.errors import Conflict, ModelUnavailable
from learnlib.ingest.pipeline import Progress, ingest, reindex
from learnlib.library import Library
from learnlib.retrieval.search import Scope, find_excerpts, search
from learnlib.topics import refresh_if_stale


@pytest.fixture
def folder(tmp_path, make_docx):
    root = tmp_path / "books"
    make_docx("water.docx", "# Water", "Water boils at one hundred degrees.", folder=root)
    make_docx("sub/plants.docx", "# Plants", "Every plant needs light and water.", folder=root)
    return root


async def run(library: Library, root, name="Books"):
    collection_id = await ensure(library, name)
    source = library.sources["folder"]
    params = {"path": str(root)}
    items = [i async for i in source.items(params, library.source_context())]
    progress = Progress()
    await ingest(library, collection_id, "folder", items, progress, source.complete_origin(params))
    return progress


def counts(p):
    return (p.added, p.updated, p.unchanged, p.removed, len(p.errors))


async def rows(library, *columns):
    async with library.db.session() as session:
        return [tuple(r) for r in await session.execute(select(*columns))]


async def test_running_again_changes_nothing(library, folder, ollama):
    assert counts(await run(library, folder)) == (2, 0, 0, 0, 0)
    before = await rows(library, Chunk.id, Chunk.content)
    ollama.embedded.clear()
    assert counts(await run(library, folder)) == (0, 0, 2, 0, 0)
    assert await rows(library, Chunk.id, Chunk.content) == before
    assert ollama.embedded == []


async def test_changed_moved_and_deleted_files(library, folder, make_docx):
    await run(library, folder)
    ids = dict(await rows(library, Document.external_id, Document.id))
    make_docx("water.docx", "Ice is frozen water.", folder=folder)
    shutil.move(folder / "sub/plants.docx", folder / "botany.docx")
    assert counts(await run(library, folder)) == (0, 1, 1, 0, 0)
    now = dict(await rows(library, Document.external_id, Document.id))
    assert now == {"water.docx": ids["water.docx"], "botany.docx": ids["sub/plants.docx"]}  # bookmarks survive
    contents = [c for (c,) in await rows(library, Chunk.content)]
    assert any("Ice" in c for c in contents) and not any("boils" in c for c in contents)
    (folder / "water.docx").unlink()
    assert counts(await run(library, folder)) == (0, 0, 1, 1, 0)


async def test_an_empty_folder_does_not_empty_the_library(library, folder):
    await run(library, folder)
    for path in folder.rglob("*.docx"):
        path.unlink()
    progress = await run(library, folder)
    assert progress.removed == 0 and "kept" in progress.warnings[0]["message"]


async def test_one_folder_does_not_remove_what_came_from_another(library, folder, tmp_path, make_docx):
    await run(library, folder)
    make_docx("moon.docx", "The moon circles the earth.", folder=tmp_path / "more")
    assert counts(await run(library, tmp_path / "more")) == (1, 0, 0, 0, 0)
    assert len(await rows(library, Document.id)) == 3


async def test_a_copy_in_another_folder_does_not_take_the_document_over(library, folder, tmp_path):
    await run(library, folder)
    (tmp_path / "more").mkdir()
    shutil.copy(folder / "water.docx", tmp_path / "more/water.docx")
    before = await rows(library, Document.id, Document.origin)
    assert counts(await run(library, tmp_path / "more")) == (0, 0, 1, 0, 0)
    assert await rows(library, Document.id, Document.origin) == before


async def test_bad_files_do_not_stop_good_ones_and_do_not_replace_old_versions(library, folder):
    await run(library, folder)
    (folder / "water.docx").write_bytes(b"PK damaged")
    (folder / "old.doc").write_bytes(b"x")
    (folder / "~$lock.docx").write_bytes(b"x")
    progress = await run(library, folder)
    assert counts(progress) == (0, 0, 1, 0, 2)
    assert {e["item"] for e in progress.errors} == {"water.docx", "old.doc"}
    assert any("boils" in c for (c,) in await rows(library, Chunk.content))


async def test_the_same_file_twice_is_stored_once(library, folder):
    shutil.copy(folder / "water.docx", folder / "zz copy.docx")
    progress = await run(library, folder)
    assert counts(progress) == (2, 0, 1, 0, 0)
    assert "already here" in progress.warnings[0]["message"]


async def test_stopping_half_way_keeps_what_was_done(library, folder, ollama, monkeypatch):
    original = library.embedder.embed_documents
    calls = 0

    async def fail_second(items):
        nonlocal calls
        calls += 1
        if calls == 2:
            ollama.down = True
        return await original(items)

    monkeypatch.setattr(library.embedder, "embed_documents", fail_second)
    with pytest.raises(ModelUnavailable):
        await run(library, folder)
    ollama.down = False
    assert counts(await run(library, folder)) == (1, 0, 1, 0, 0)


async def test_settings_that_change_the_excerpts_renew_them(make_library, folder):
    await run(await make_library(), folder)
    library = await make_library(ingest={"chunk_tokens": 100})
    assert counts(await run(library, folder)) == (0, 2, 0, 0, 0)


async def test_vectors_of_two_models_are_never_mixed(make_library, folder, ollama):
    old = await make_library()
    await run(old, folder)
    ollama.models.append("new-model:latest")
    ollama.dimensions = 64
    new = await make_library(embedding={"model": "new-model:latest"})
    new.embedder.model = "new-model:latest"
    with pytest.raises(Conflict, match="reindex"):
        await run(new, folder)
    progress = Progress()
    await reindex(new, progress)
    assert progress.done == 2
    assert counts(await run(new, folder)) == (0, 0, 2, 0, 0)
    async with new.db.session() as session:
        assert (await search(new, session, "boils", Scope()))[0].title == "Water"
        assert not await old.index_is_current(session)
        keys = set(await session.scalars(select(Document.index_key)))
    assert keys == {new.index_key}


async def test_two_writers_at_once_are_prevented(library, folder):
    other = Library(library.settings)
    async with library.db.writer_lock() as first, other.db.writer_lock() as second:
        assert (first, second) == (True, False)
    async with other.db.writer_lock() as free:
        assert free
    await other.close()


async def test_setup_can_run_many_times(library):
    await library.db.setup()
    await library.db.setup()


# ---------------------------------------------------------------- retrieval


async def add(library, make_docx, tmp_path, files, name="Books"):
    root = tmp_path / name
    for filename, paragraphs in files.items():
        make_docx(filename, *paragraphs, folder=root)
    await run(library, root, name)
    async with library.db.session() as session:
        return await session.scalar(select(Collection.id).where(Collection.name == name))


async def find(library, question, **scope):
    async with library.db.session() as session:
        return await find_excerpts(library, session, question, Scope(**scope))


async def test_questions_cross_languages(library, make_docx, tmp_path):
    await add(library, make_docx, tmp_path, {
        "ne.docx": ["बिरुवाले प्रकाश संश्लेषण गरेर खाना बनाउँछ।"], "en.docx": ["Granite is a hard rock."],
    })  # fmt: skip
    assert [h.title for h in await find(library, "What is photosynthesis?")] == ["ne"]


async def test_nepali_words_are_found_in_any_form(library, make_docx, tmp_path):
    await add(
        library, make_docx, tmp_path, {"a.docx": ["लुम्बिनीमा गौतम बुद्धको जन्म भएको थियो।"], "b.docx": ["चिया पहाडमा फल्छ।"]}
    )
    hits = await find(library, "लुम्बिनीको बारेमा बताउनुहोस्")
    assert hits[0].title == "a" and hits[0].coverage > 0.5


async def test_unrelated_questions_find_nothing(library, make_docx, tmp_path):
    await add(library, make_docx, tmp_path, {"a.docx": ["Granite is a hard rock."]})
    assert await find(library, "Who won the football cup?") == []
    assert await find(library, "?!") == []


async def test_a_thick_book_does_not_crowd_out_a_thin_one(library, make_docx, tmp_path):
    thick = [f"# Part {n}\n" for n in range(1)] + [
        f"Volcano fact {w}: a volcano can erupt with lava and ash, and this volcano is {w}. " * 6
        for w in ("tall", "wide", "old", "young", "quiet", "loud", "red", "grey")
    ]
    await add(
        library, make_docx, tmp_path, {"thick.docx": thick, "thin.docx": ["A volcano is a mountain that can erupt."]}
    )
    hits = await find(library, "volcano erupt")
    assert {h.title for h in hits} == {"thin", "Part 0"} or {h.title for h in hits} == {"thin", "thick"}
    assert sum(h.title != "thin" for h in hits) >= 2
    async with library.db.session() as session:
        assert "thin" in [h.title for h in (await search(library, session, "volcano", Scope()))[:3]]


async def test_scope(library, make_docx, tmp_path):
    first = await add(library, make_docx, tmp_path, {"a.docx": ["Granite is a hard rock."]}, "One")
    second = await add(library, make_docx, tmp_path, {"b.docx": ["Granite is found in mountains."]}, "Two")
    assert [h.title for h in await find(library, "granite", collection_id=first)] == ["a"]
    assert [h.title for h in await find(library, "granite", collection_id=second)] == ["b"]
    document_id = (await rows(library, Document.id))[0][0]
    assert len(await find(library, "granite", document_id=document_id)) == 1


@pytest.mark.parametrize("query", ["it's", "a & b | !c", "\\' :* <->", "'; DROP TABLE x; --", "%_", "x" * 500, "१२३"])
async def test_strange_searches_are_harmless(library, make_docx, tmp_path, query):
    await add(library, make_docx, tmp_path, {"a.docx": ["It's a rock & a stone."]})
    async with library.db.session() as session:
        await search(library, session, query, Scope())


async def test_topics(library, make_docx, tmp_path):
    files = {f"river{n}.docx": [f"नदी र पानी। यो नदी नम्बर {n} हो। नदीमा पानी बग्छ।"] for n in range(3)}
    files |= {
        f"rock{n}.docx": [f"Granite and basalt rocks. Rocks number {n}. Granite rocks are hard."] for n in range(3)
    }
    collection_id = await add(library, make_docx, tmp_path, files)
    await refresh_if_stale(library, collection_id)
    from learnlib.db.models import Topic, TopicDocument

    topics = await rows(library, Topic.id, Topic.keywords)
    assert len(topics) == 2
    for topic_id, keywords in topics:
        async with library.db.session() as session:
            titles = list(await session.scalars(
                select(Document.title).join(TopicDocument, TopicDocument.document_id == Document.id)
                .where(TopicDocument.topic_id == topic_id)))  # fmt: skip
        assert len({t[:4] for t in titles}) == 1
        assert ("granite" in keywords) == titles[0].startswith("rock")


async def test_deleting_a_collection_removes_everything_in_it(library, folder):
    await run(library, folder)
    async with library.db.session.begin() as session:
        await session.delete(await session.scalar(select(Collection)))
    async with library.db.session() as session:
        assert await session.scalar(select(func.count()).select_from(Chunk)) == 0
