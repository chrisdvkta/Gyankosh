"""How stored rows look in the API."""

from __future__ import annotations

from typing import Any

from learnlib.db.models import Collection, Document, Job

_JOB_FIELDS = (
    "id", "kind", "collection_id", "status", "total", "done", "current", "added", "updated", "unchanged",
    "removed", "errors", "warnings", "created_at", "finished_at",
)  # fmt: skip


def document_view(document: Document) -> dict[str, Any]:
    return {
        "id": document.id,
        "collection_id": document.collection_id,
        "title": document.title,
        "source": document.source,
        "filename": document.filename,
        "language": document.language,
        "page_count": document.page_count,
        "chunk_count": document.chunk_count,
        "excerpt": document.excerpt,
        "metadata": document.details,
        "warnings": document.warnings,
        "created_at": document.created_at,
        "updated_at": document.updated_at,
    }


def collection_view(collection: Collection, document_count: int) -> dict[str, Any]:
    return {
        "id": collection.id,
        "name": collection.name,
        "description": collection.description,
        "language": collection.language,
        "document_count": document_count,
        "created_at": collection.created_at,
    }


def job_view(job: Job) -> dict[str, Any]:
    return {name: getattr(job, name) for name in _JOB_FIELDS}
