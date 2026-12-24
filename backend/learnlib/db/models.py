"""Tables. Everything lives in its own PostgreSQL schema, so an existing database can be shared safely."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import numpy as np
from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Index, MetaData, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

SCHEMA = "learnlib"


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA)
    type_annotation_map = {datetime: DateTime(timezone=True), dict[str, Any]: JSONB, list[Any]: JSONB, str: Text}


def as_array(vector: Any) -> np.ndarray:
    """A stored vector as numbers. The type the driver returns differs between versions of pgvector-python."""
    if hasattr(vector, "to_numpy"):
        vector = vector.to_numpy()
    return np.asarray(vector, dtype=np.float32)


def _uuid_key() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _now() -> Mapped[datetime]:
    return mapped_column(server_default=func.now())


def _references(target: str, on_delete: str = "CASCADE", **kwargs: Any) -> Any:
    return mapped_column(ForeignKey(f"{SCHEMA}.{target}", ondelete=on_delete), **kwargs)


class Meta(Base):
    __tablename__ = "meta"
    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[dict[str, Any]]


class Profile(Base):
    __tablename__ = "profiles"
    id: Mapped[uuid.UUID] = _uuid_key()
    name: Mapped[str]
    name_key: Mapped[str] = mapped_column(unique=True)
    created_at: Mapped[datetime] = _now()


class Collection(Base):
    __tablename__ = "collections"
    id: Mapped[uuid.UUID] = _uuid_key()
    name: Mapped[str]
    name_key: Mapped[str] = mapped_column(unique=True)
    description: Mapped[str] = mapped_column(server_default="")
    language: Mapped[str | None] = mapped_column(String(8))
    created_at: Mapped[datetime] = _now()
    # Topics are stale when the documents changed after they were generated.
    documents_changed_at: Mapped[datetime | None]
    topics_generated_at: Mapped[datetime | None]


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("collection_id", "source", "origin", "external_id"),
        Index("ix_documents_listing", "collection_id", "created_at", "id"),
        Index("ix_documents_content", "collection_id", "content_hash"),
    )
    id: Mapped[uuid.UUID] = _uuid_key()
    collection_id: Mapped[uuid.UUID] = _references("collections.id")
    title: Mapped[str]
    source: Mapped[str]
    origin: Mapped[str] = mapped_column(server_default="")  # e.g. the folder a file was found in
    external_id: Mapped[str]  # e.g. the path inside that folder, or an arXiv number
    filename: Mapped[str | None]
    language: Mapped[str | None] = mapped_column(String(8))
    page_count: Mapped[int | None]
    chunk_count: Mapped[int]
    excerpt: Mapped[str]
    details: Mapped[dict[str, Any]] = mapped_column("metadata")
    warnings: Mapped[list[Any]]
    content_hash: Mapped[str]
    fingerprint: Mapped[str]  # content plus the settings it was processed with
    embedding: Mapped[Any | None] = mapped_column(HALFVEC(), deferred=True)  # mean of the chunk vectors
    index_key: Mapped[str]
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = _now()


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "ordinal"),
        Index("ix_chunks_terms", "terms", postgresql_using="gin"),
        Index("ix_chunks_index_key", "index_key"),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    document_id: Mapped[uuid.UUID] = _references("documents.id")
    collection_id: Mapped[uuid.UUID] = _references("collections.id", index=True)
    ordinal: Mapped[int]
    page: Mapped[int | None]
    heading: Mapped[str | None]
    content: Mapped[str]
    content_hash: Mapped[str]
    terms: Mapped[str] = mapped_column(TSVECTOR)
    embedding: Mapped[Any] = mapped_column(HALFVEC())
    # Which model and settings made `embedding` and `terms`. Rows with different keys are never compared.
    index_key: Mapped[str]


class Summary(Base):
    __tablename__ = "summaries"
    document_id: Mapped[uuid.UUID] = _references("documents.id", primary_key=True)
    language: Mapped[str] = mapped_column(String(8), primary_key=True)
    text: Mapped[str]
    partial: Mapped[bool]
    model: Mapped[str]
    created_at: Mapped[datetime] = _now()


class Topic(Base):
    __tablename__ = "topics"
    id: Mapped[uuid.UUID] = _uuid_key()
    collection_id: Mapped[uuid.UUID] = _references("collections.id", index=True)
    position: Mapped[int]
    name: Mapped[str]
    keywords: Mapped[list[Any]]


class TopicDocument(Base):
    __tablename__ = "topic_documents"
    topic_id: Mapped[uuid.UUID] = _references("topics.id", primary_key=True)
    document_id: Mapped[uuid.UUID] = _references("documents.id", primary_key=True, index=True)


class SavedDocument(Base):
    __tablename__ = "saved_documents"
    profile_id: Mapped[uuid.UUID] = _references("profiles.id", primary_key=True)
    document_id: Mapped[uuid.UUID] = _references("documents.id", primary_key=True, index=True)
    saved_at: Mapped[datetime] = _now()


class ChatSession(Base):
    __tablename__ = "sessions"
    id: Mapped[uuid.UUID] = _uuid_key()
    profile_id: Mapped[uuid.UUID] = _references("profiles.id", index=True)
    collection_id: Mapped[uuid.UUID | None] = _references("collections.id", "SET NULL", index=True)
    document_id: Mapped[uuid.UUID | None] = _references("documents.id", "SET NULL", index=True)
    title: Mapped[str]
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = _now()


class ChatMessage(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    session_id: Mapped[uuid.UUID] = _references("sessions.id", index=True)
    role: Mapped[str]
    content: Mapped[str]
    sources: Mapped[list[Any]]
    citations: Mapped[list[Any]]
    abstained: Mapped[bool]
    created_at: Mapped[datetime] = _now()


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[uuid.UUID] = _uuid_key()
    kind: Mapped[str]
    collection_id: Mapped[uuid.UUID | None] = _references("collections.id", index=True)
    status: Mapped[str] = mapped_column(server_default="queued")
    total: Mapped[int] = mapped_column(server_default="0")
    done: Mapped[int] = mapped_column(server_default="0")
    current: Mapped[str | None]
    added: Mapped[int] = mapped_column(server_default="0")
    updated: Mapped[int] = mapped_column(server_default="0")
    unchanged: Mapped[int] = mapped_column(server_default="0")
    removed: Mapped[int] = mapped_column(server_default="0")
    errors: Mapped[list[Any]] = mapped_column(server_default="[]")
    warnings: Mapped[list[Any]] = mapped_column(server_default="[]")
    created_at: Mapped[datetime] = _now()
    finished_at: Mapped[datetime | None]
