"""Profiles, saved documents and conversations."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Header, Request
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from learnlib.api.deps import Body, CurrentProfile, LibraryDep, is_admin, one_line
from learnlib.api.views import document_view
from learnlib.db.models import ChatMessage, ChatSession, Document, Profile, SavedDocument
from learnlib.errors import AdminRequired, Conflict, NotFound

router = APIRouter()


class NewProfile(Body):
    name: one_line(1, 60)


def _profile_view(profile: Profile) -> dict[str, Any]:
    return {"id": profile.id, "name": profile.name, "created_at": profile.created_at}


@router.get("/profiles", tags=["profiles"])
async def list_profiles(library: LibraryDep) -> dict[str, Any]:
    async with library.db.session() as session:
        rows = await session.scalars(select(Profile).order_by(Profile.name_key))
        return {"profiles": [_profile_view(p) for p in rows]}


@router.post("/profiles", status_code=201, tags=["profiles"])
async def create_profile(body: NewProfile, library: LibraryDep) -> dict[str, Any]:
    async with library.db.session.begin() as session:
        profile = await session.scalar(
            insert(Profile)
            .values(name=body.name, name_key=body.name.casefold())
            .on_conflict_do_nothing(index_elements=[Profile.name_key])
            .returning(Profile)
        )
        if profile is None:
            raise Conflict("This name is already taken.")
        return _profile_view(profile)


@router.delete("/profiles/{profile_id}", status_code=204, tags=["profiles"])
async def delete_profile(
    profile_id: UUID,
    request: Request,
    library: LibraryDep,
    x_profile_id: Annotated[str | None, Header()] = None,
    x_admin_token: Annotated[str | None, Header()] = None,
) -> None:
    # Without this a slip in one browser could delete somebody else's profile.
    own = (x_profile_id or "").strip().lower() == str(profile_id)
    if not own and not (x_admin_token and is_admin(request, x_admin_token)):
        raise AdminRequired("Only the profile itself or an admin can do this.")
    async with library.db.session.begin() as session:
        if await session.scalar(delete(Profile).where(Profile.id == profile_id).returning(Profile.id)) is None:
            raise NotFound("This profile does not exist.")


# ---------------------------------------------------------------- saved documents


@router.get("/saved", tags=["saved"])
async def list_saved(profile_id: CurrentProfile, library: LibraryDep) -> dict[str, Any]:
    async with library.db.session() as session:
        rows = await session.execute(
            select(Document, SavedDocument.saved_at)
            .join(SavedDocument, SavedDocument.document_id == Document.id)
            .where(SavedDocument.profile_id == profile_id)
            .order_by(SavedDocument.saved_at.desc(), Document.id)
        )
        return {"documents": [document_view(document) | {"saved_at": saved_at} for document, saved_at in rows]}


@router.put("/saved/{document_id}", status_code=204, tags=["saved"])
async def save_document(document_id: UUID, profile_id: CurrentProfile, library: LibraryDep) -> None:
    async with library.db.session.begin() as session:
        # Locked, so that it cannot be deleted before the bookmark is stored.
        found = await session.scalar(
            select(Document.id).where(Document.id == document_id).with_for_update(key_share=True, read=True)
        )
        if found is None:
            raise NotFound("This document does not exist.")
        await session.execute(
            insert(SavedDocument).values(profile_id=profile_id, document_id=document_id).on_conflict_do_nothing()
        )


@router.delete("/saved/{document_id}", status_code=204, tags=["saved"])
async def unsave_document(document_id: UUID, profile_id: CurrentProfile, library: LibraryDep) -> None:
    async with library.db.session.begin() as session:
        await session.execute(
            delete(SavedDocument).where(
                SavedDocument.profile_id == profile_id, SavedDocument.document_id == document_id
            )
        )


# ---------------------------------------------------------------- conversations


def _session_view(session: ChatSession, message_count: int) -> dict[str, Any]:
    return {
        "id": session.id,
        "title": session.title,
        "collection_id": session.collection_id,
        "document_id": session.document_id,
        "message_count": message_count,
        "created_at": session.created_at,
        "updated_at": session.updated_at,
    }


@router.get("/sessions", tags=["sessions"])
async def list_sessions(profile_id: CurrentProfile, library: LibraryDep) -> dict[str, Any]:
    count = select(func.count()).where(ChatMessage.session_id == ChatSession.id).scalar_subquery()
    async with library.db.session() as session:
        rows = await session.execute(
            select(ChatSession, count)
            .where(ChatSession.profile_id == profile_id)
            .order_by(ChatSession.updated_at.desc(), ChatSession.id)
        )
        return {"sessions": [_session_view(s, n) for s, n in rows]}


@router.get("/sessions/{session_id}", tags=["sessions"])
async def get_session(session_id: UUID, profile_id: CurrentProfile, library: LibraryDep) -> dict[str, Any]:
    async with library.db.session() as session:
        found = await session.scalar(
            select(ChatSession).where(ChatSession.id == session_id, ChatSession.profile_id == profile_id)
        )
        if found is None:
            raise NotFound("This conversation does not exist.")
        messages = list(
            await session.scalars(
                select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.id)
            )
        )
    return _session_view(found, len(messages)) | {
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "sources": m.sources,
                "citations": m.citations,
                "abstained": m.abstained,
                "created_at": m.created_at,
            }
            for m in messages
        ]
    }


@router.delete("/sessions/{session_id}", status_code=204, tags=["sessions"])
async def delete_session(session_id: UUID, profile_id: CurrentProfile, library: LibraryDep) -> None:
    async with library.db.session.begin() as session:
        deleted = await session.scalar(
            delete(ChatSession)
            .where(ChatSession.id == session_id, ChatSession.profile_id == profile_id)
            .returning(ChatSession.id)
        )
        if deleted is None:
            raise NotFound("This conversation does not exist.")
