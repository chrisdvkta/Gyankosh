"""Collections, documents, adding material, topics."""

from __future__ import annotations

import asyncio
import shutil
import tempfile
from pathlib import Path, PurePosixPath
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query, Request
from python_multipart.exceptions import FormParserError
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from starlette.datastructures import UploadFile

from learnlib import parsers
from learnlib.api.deps import (
    Admin,
    Body,
    JobsDep,
    LibraryDep,
    check_language,
    cleaned,
    get_collection,
    get_document,
    one_line,
)
from learnlib.api.views import collection_view, document_view, job_view
from learnlib.db.models import Collection, Document, Job, Topic, TopicDocument
from learnlib.errors import Busy, Conflict, InvalidInput, NotFound, TooLarge
from learnlib.ingest.pipeline import Progress, ingest, touch
from learnlib.library import Library
from learnlib.sources.folder import file_item
from learnlib.text import clean
from learnlib.text import one_line as join_lines
from learnlib.topics import refresh_topics

router = APIRouter()

Page = Annotated[int, Query(ge=1, le=100_000)]
Limit = Annotated[int, Query(ge=1, le=100)]


# ---------------------------------------------------------------- collections


class NewCollection(Body):
    name: one_line(1, 120)
    description: cleaned(0, 2000) = ""
    language: str | None = None


_DOCUMENT_COUNT = (
    select(func.count()).where(Document.collection_id == Collection.id).correlate(Collection).scalar_subquery()
)


@router.get("/collections", tags=["collections"])
async def list_collections(library: LibraryDep) -> dict[str, Any]:
    async with library.db.session() as session:
        rows = await session.execute(select(Collection, _DOCUMENT_COUNT).order_by(Collection.name_key))
        return {"collections": [collection_view(c, n) for c, n in rows]}


@router.post("/collections", status_code=201, tags=["collections"], dependencies=[Admin])
async def create_collection(body: NewCollection, library: LibraryDep) -> dict[str, Any]:
    check_language(library, body.language)
    async with library.db.session.begin() as session:
        collection = await session.scalar(
            insert(Collection)
            .values(name=body.name, name_key=body.name.casefold(), description=body.description, language=body.language)
            .on_conflict_do_nothing(index_elements=[Collection.name_key])
            .returning(Collection)
        )
        if collection is None:
            raise Conflict("There is already a collection with this name.")
        return collection_view(collection, 0)


@router.delete("/collections/{collection_id}", status_code=204, tags=["collections"], dependencies=[Admin])
async def delete_collection(collection_id: UUID, library: LibraryDep, jobs: JobsDep) -> None:
    if await jobs.is_active(collection_id):
        raise _busy()
    async with library.db.writer_lock() as mine:
        if not mine:
            raise _busy()
        async with library.db.session.begin() as session:
            await get_collection(session, collection_id)
            await session.execute(delete(Collection).where(Collection.id == collection_id))


class _StillWorking(Busy):
    status = 409


def _busy() -> _StillWorking:
    return _StillWorking("Material is being added right now. Try again when that has finished.")


# ---------------------------------------------------------------- documents


async def _document_page(library: Library, page: int, limit: int, *conditions: Any) -> dict[str, Any]:
    async with library.db.session() as session:
        total = await session.scalar(select(func.count()).select_from(Document).where(*conditions)) or 0
        rows = await session.scalars(
            select(Document)
            .where(*conditions)
            .order_by(Document.created_at.desc(), Document.id)
            .offset((page - 1) * limit)
            .limit(limit)
        )
        documents = [document_view(d) for d in rows]
    return {"documents": documents, "total": total, "page": page, "limit": limit, "has_more": page * limit < total}


@router.get("/collections/{collection_id}/documents", tags=["documents"])
async def list_documents(collection_id: UUID, library: LibraryDep, page: Page = 1, limit: Limit = 20) -> dict[str, Any]:
    async with library.db.session() as session:
        await get_collection(session, collection_id)
    return await _document_page(library, page, limit, Document.collection_id == collection_id)


@router.get("/documents/{document_id}", tags=["documents"])
async def read_document(document_id: UUID, library: LibraryDep) -> dict[str, Any]:
    async with library.db.session() as session:
        return document_view(await get_document(session, document_id))


@router.delete("/documents/{document_id}", status_code=204, tags=["documents"], dependencies=[Admin])
async def delete_document(document_id: UUID, library: LibraryDep) -> None:
    async with library.db.session.begin() as session:
        collection_id = await session.scalar(
            delete(Document).where(Document.id == document_id).returning(Document.collection_id)
        )
        if collection_id is None:
            raise NotFound("This document does not exist.")
        await touch(session, collection_id)


@router.get("/documents/{document_id}/related", tags=["documents"])
async def related_documents(document_id: UUID, library: LibraryDep, limit: Limit = 5) -> dict[str, Any]:
    async with library.db.session() as session:
        await get_document(session, document_id)
        own = (
            await session.execute(
                select(Document.embedding, Document.index_key, Document.collection_id).where(Document.id == document_id)
            )
        ).one_or_none()
        if own is None or own.embedding is None:
            return {"documents": []}
        distance = Document.embedding.cosine_distance(own.embedding)
        rows = await session.execute(
            select(Document, (1 - distance).label("score"))
            .where(
                Document.collection_id == own.collection_id,
                Document.id != document_id,
                Document.index_key == own.index_key,
                Document.embedding.is_not(None),
            )
            .order_by(distance, Document.id)
            .limit(limit)
        )
        return {
            "documents": [
                document_view(document) | {"score": round(min(1.0, max(0.0, float(score))), 4)}
                for document, score in rows
            ]
        }


# ---------------------------------------------------------------- adding material


@router.post("/collections/{collection_id}/upload", status_code=202, tags=["ingestion"], dependencies=[Admin])
async def upload(collection_id: UUID, request: Request, library: LibraryDep, jobs: JobsDep) -> dict[str, Any]:
    """Multipart form, field `files`, repeatable."""
    limits = library.settings.ingest
    async with library.db.session() as session:
        await get_collection(session, collection_id)
        await library.require_current_index(session)
    if not request.headers.get("content-type", "").lower().startswith("multipart/form-data"):
        raise InvalidInput("Send the files as a form (multipart/form-data).")
    context = library.source_context()
    try:
        form = await request.form(max_files=limits.max_files + 1, max_fields=20)
    except FormParserError:
        raise InvalidInput("The upload is damaged. Try again.") from None
    try:
        files = [f for f in form.getlist("files") if isinstance(f, UploadFile) and f.filename]
        if not files:
            raise InvalidInput("Choose at least one file.")
        if len(files) > limits.max_files:
            raise InvalidInput(f"Add at most {limits.max_files} files at a time.")
        names = _file_names([f.filename or "" for f in files])
        for name, file in zip(names, files, strict=True):
            if reason := parsers.unsupported_reason(name):
                raise InvalidInput(reason)
            if (file.size or 0) > library.max_file_bytes:
                raise TooLarge(f"{name} is larger than {limits.max_file_mb} MB.")
        folder = Path(await asyncio.to_thread(tempfile.mkdtemp, prefix="upload-", dir=context.temp_dir))

        def discard() -> None:
            shutil.rmtree(folder, ignore_errors=True)

        try:
            items = []
            for number, (name, file) in enumerate(zip(names, files, strict=True)):
                # The user's file name is never used as a path.
                path = folder / f"{number}{PurePosixPath(name).suffix.lower()}"
                await asyncio.to_thread(_copy, file, path)
                items.append(file_item(path, name, context))

            async def work(progress: Progress) -> None:
                await ingest(library, collection_id, "upload", items, progress)

            job_id = await jobs.submit("upload", collection_id, work, cleanup=discard)
        except BaseException:
            discard()
            raise
    finally:
        await form.close()
    return {"job_id": job_id}


def _copy(file: UploadFile, path: Path) -> None:
    file.file.seek(0)
    with path.open("wb") as out:
        shutil.copyfileobj(file.file, out, 1024 * 1024)


def _file_names(given: list[str]) -> list[str]:
    """The last part of each name, made unique: two files called book.pdf are two documents."""
    names: list[str] = []
    for raw in given:
        name = join_lines(clean(raw.replace("\\", "/").rsplit("/", 1)[-1])) or "file"
        path = PurePosixPath(name)
        stem, suffix = path.stem[:150], path.suffix[:10]
        name, number = f"{stem}{suffix}", 2
        while name in names:
            name, number = f"{stem} ({number}){suffix}", number + 1
        names.append(name)
    return names


class Import(Body):
    source: str
    params: dict[str, Any] = {}


@router.post("/collections/{collection_id}/import", status_code=202, tags=["ingestion"], dependencies=[Admin])
async def import_from_source(collection_id: UUID, body: Import, library: LibraryDep, jobs: JobsDep) -> dict[str, Any]:
    source = library.sources.get(body.source)
    if source is None or not source.importable:
        raise InvalidInput("This source does not exist or can only be used from the command line.")
    params = source.read_params(body.params)
    async with library.db.session() as session:
        await get_collection(session, collection_id)
        await library.require_current_index(session)
    context = library.source_context()

    async def work(progress: Progress) -> None:
        items = [item async for item in source.items(params, context)]
        await ingest(library, collection_id, source.id, items, progress, source.complete_origin(params))

    return {"job_id": await jobs.submit("import", collection_id, work)}


@router.get("/jobs", tags=["ingestion"])
async def list_jobs(library: LibraryDep, collection_id: UUID | None = None) -> dict[str, Any]:
    statement = select(Job).order_by(Job.created_at.desc(), Job.id).limit(20)
    if collection_id is not None:
        statement = statement.where(Job.collection_id == collection_id)
    async with library.db.session() as session:
        return {"jobs": [job_view(j) for j in await session.scalars(statement)]}


@router.get("/jobs/{job_id}", tags=["ingestion"])
async def read_job(job_id: UUID, library: LibraryDep) -> dict[str, Any]:
    async with library.db.session() as session:
        job = await session.get(Job, job_id)
        if job is None:
            raise NotFound("This job does not exist.")
        return job_view(job)


# ---------------------------------------------------------------- topics


@router.get("/collections/{collection_id}/topics", tags=["topics"])
async def list_topics(collection_id: UUID, library: LibraryDep) -> dict[str, Any]:
    async with library.db.session() as session:
        collection = await get_collection(session, collection_id)
        count = select(func.count()).where(TopicDocument.topic_id == Topic.id).correlate(Topic).scalar_subquery()
        rows = await session.execute(
            select(Topic, count.label("n")).where(Topic.collection_id == collection_id).order_by(Topic.position)
        )
        # Deleting documents can leave a topic empty until the next refresh.
        topics = [
            {"id": topic.id, "name": topic.name, "keywords": topic.keywords, "document_count": n}
            for topic, n in rows
            if n
        ]
    changed, generated = collection.documents_changed_at, collection.topics_generated_at
    return {
        "topics": topics,
        "stale": changed is not None and (generated is None or changed > generated),
        "generated_at": generated,
    }


@router.post("/collections/{collection_id}/topics/refresh", tags=["topics"], dependencies=[Admin])
async def refresh(collection_id: UUID, library: LibraryDep) -> dict[str, Any]:
    async with library.db.session() as session:
        await get_collection(session, collection_id)
        await library.require_current_index(session)
    await refresh_topics(library, collection_id)
    return await list_topics(collection_id, library)


@router.get("/collections/{collection_id}/topics/{topic_id}/documents", tags=["topics"])
async def topic_documents(
    collection_id: UUID, topic_id: UUID, library: LibraryDep, page: Page = 1, limit: Limit = 20
) -> dict[str, Any]:
    async with library.db.session() as session:
        topic = await session.get(Topic, topic_id)
        if topic is None or topic.collection_id != collection_id:
            raise NotFound("This topic does not exist any more. Reload the topics.")
    members = select(TopicDocument.document_id).where(TopicDocument.topic_id == topic_id)
    return await _document_page(library, page, limit, Document.id.in_(members))
