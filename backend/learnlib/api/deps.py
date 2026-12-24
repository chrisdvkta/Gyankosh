"""What the routes need from a request."""

from __future__ import annotations

import hmac
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, Header, Request
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, StringConstraints
from sqlalchemy.ext.asyncio import AsyncSession

from learnlib import text
from learnlib.config import Settings, is_loopback
from learnlib.db.models import Collection, Document, Profile
from learnlib.errors import AdminDisabled, AdminRequired, InvalidInput, LibraryError, NotFound
from learnlib.ingest.jobs import JobRunner
from learnlib.library import Library


class NotReady(LibraryError):
    status, code = 503, "db_unavailable"


def _library(request: Request) -> Library:
    """The library, once the database is set up."""
    if not request.app.state.ready:
        raise NotReady("The database is not ready. Check that PostgreSQL is running.")
    return request.app.state.library


def _jobs(request: Request) -> JobRunner:
    return request.app.state.jobs


LibraryDep = Annotated[Library, Depends(_library)]
JobsDep = Annotated[JobRunner, Depends(_jobs)]


def admin_required(settings: Settings) -> bool:
    return settings.server.admin_token is not None or not settings.server.is_loopback


def _admin(request: Request, x_admin_token: Annotated[str | None, Header()] = None) -> None:
    server = request.app.state.library.settings.server
    from_here = request.client is not None and is_loopback(request.client.host)
    if server.admin_token is None:
        if server.is_loopback and from_here:
            return
        raise AdminDisabled("Changes are switched off: the server is open to the network but has no admin token.")
    if x_admin_token is None or not hmac.compare_digest(
        x_admin_token.encode(), server.admin_token.get_secret_value().encode()
    ):
        raise AdminRequired("The admin token is missing or wrong.")


Admin = Depends(_admin)


def is_admin(request: Request, token: str | None) -> bool:
    try:
        _admin(request, token)
    except LibraryError:
        return False
    return True


def _profile_id(x_profile_id: Annotated[str | None, Header()] = None) -> UUID | None:
    if x_profile_id is None or not x_profile_id.strip():
        return None
    try:
        return UUID(x_profile_id.strip())
    except ValueError:
        raise BadProfile("The X-Profile-Id header is not a valid id.") from None


class BadProfile(LibraryError):
    status, code = 400, "bad_request"


async def _optional_profile(
    library: LibraryDep, profile_id: Annotated[UUID | None, Depends(_profile_id)]
) -> UUID | None:
    if profile_id is None:
        return None
    async with library.db.session() as session:
        if await session.get(Profile, profile_id) is None:
            raise NotFound("This profile does not exist any more.")
    return profile_id


async def _required_profile(profile_id: Annotated[UUID | None, Depends(_optional_profile)]) -> UUID:
    if profile_id is None:
        raise BadProfile("Choose a profile first: the X-Profile-Id header is missing.")
    return profile_id


OptionalProfile = Annotated[UUID | None, Depends(_optional_profile)]
CurrentProfile = Annotated[UUID, Depends(_required_profile)]


# ---------------------------------------------------------------- request bodies


def _clean(value: Any) -> Any:
    return text.clean(value) if isinstance(value, str) else value


def cleaned(minimum: int, maximum: int) -> Any:
    """Text without control characters, which PostgreSQL cannot store; the length is checked after cleaning."""
    return Annotated[str, BeforeValidator(_clean), StringConstraints(min_length=minimum, max_length=maximum)]


def one_line(minimum: int, maximum: int) -> Any:
    return Annotated[
        str,
        BeforeValidator(lambda v: text.one_line(_clean(v)) if isinstance(v, str) else v),
        StringConstraints(min_length=minimum, max_length=maximum),
        AfterValidator(str),
    ]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


def check_language(library: Library, code: str | None) -> str | None:
    if code is not None and code not in library.languages:
        raise InvalidInput(f"Unknown language. Choose one of: {', '.join(library.languages)}.")
    return code


async def get_collection(session: AsyncSession, collection_id: UUID) -> Collection:
    found = await session.get(Collection, collection_id)
    if found is None:
        raise NotFound("This collection does not exist.")
    return found


async def get_document(session: AsyncSession, document_id: UUID) -> Document:
    found = await session.get(Document, document_id)
    if found is None:
        raise NotFound("This document does not exist.")
    return found
