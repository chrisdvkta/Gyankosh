"""Collections declared in the configuration."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from learnlib.db.models import Collection
from learnlib.library import Library
from learnlib.text import clean, one_line


async def ensure_configured(library: Library) -> None:
    for collection in library.settings.collections:
        await ensure(library, collection.name, collection.description, collection.language)


async def ensure(library: Library, name: str, description: str = "", language: str | None = None) -> UUID:
    """The id of the collection with this name, creating it if needed. What users changed is left alone."""
    name = one_line(clean(name))[:120]
    if not name:
        raise ValueError("a collection needs a name")
    key = name.casefold()
    async with library.db.session.begin() as session:
        await session.execute(
            insert(Collection)
            .values(name=name, name_key=key, description=clean(description), language=language)
            .on_conflict_do_nothing(index_elements=[Collection.name_key])
        )
        return (await session.scalars(select(Collection.id).where(Collection.name_key == key))).one()
