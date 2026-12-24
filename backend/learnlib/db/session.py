"""Database connection and set-up."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import asyncpg
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from learnlib.config import DatabaseConfig
from learnlib.db.models import SCHEMA, Base

SCHEMA_VERSION = 1

# Advisory locks work across processes, so the web server and the command line cannot ingest at the same time.
LOCK_SETUP = 0x4C4C_0001
LOCK_WRITER = 0x4C4C_0002


# What a database that cannot be reached or used raises. A refused login comes from the driver itself, unwrapped.
DB_ERRORS = (DBAPIError, OSError, asyncpg.PostgresError)


def connection_problem(error: Exception) -> str:
    """Says in one sentence why the database could not be used and where to look."""
    if isinstance(error, asyncpg.InvalidAuthorizationSpecificationError):
        return "The database refused the user name or password. Check database.url."
    if isinstance(error, asyncpg.InvalidCatalogNameError):
        return "The database named in database.url does not exist."
    return "The database is not answering. Check that PostgreSQL is running and that database.url is right."


class DatabaseSetupError(RuntimeError):
    """The database answers but cannot be used. The message says what to do."""


class Database:
    def __init__(self, config: DatabaseConfig):
        self.engine: AsyncEngine = create_async_engine(
            config.async_url,
            pool_size=config.pool_size,
            max_overflow=5,
            pool_pre_ping=True,
            connect_args={"timeout": 10, "server_settings": {"application_name": "learnlib"}},
        )
        self.session: async_sessionmaker[AsyncSession] = async_sessionmaker(self.engine, expire_on_commit=False)

    async def setup(self) -> None:
        """Create the extension and tables if needed. Safe to run at every start and from several processes."""
        async with self.engine.begin() as conn:
            await conn.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOCK_SETUP})
            await self._ensure_vector(conn)
            await conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}"))
            await conn.run_sync(Base.metadata.create_all)
            # Vectors stay in the row instead of a side table (TOAST), which makes full scans several times faster.
            await conn.execute(text(f"ALTER TABLE {SCHEMA}.chunks ALTER COLUMN embedding SET STORAGE MAIN"))
            await conn.execute(
                text(
                    f"INSERT INTO {SCHEMA}.meta (key, value) VALUES ('schema', jsonb_build_object('version', "  # noqa: S608
                    "CAST(:v AS int))) ON CONFLICT (key) DO NOTHING"
                ),
                {"v": SCHEMA_VERSION},
            )
            found = await conn.scalar(text(f"SELECT (value->>'version')::int FROM {SCHEMA}.meta WHERE key = 'schema'"))  # noqa: S608
        if found != SCHEMA_VERSION:
            raise DatabaseSetupError(
                f"The database was made by another version of this program (schema {found}, expected {SCHEMA_VERSION})."
            )

    @staticmethod
    async def _ensure_vector(conn: AsyncConnection) -> None:
        version = await conn.scalar(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'"))
        if version is None:
            available = await conn.scalar(text("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'"))
            if not available:
                raise DatabaseSetupError(
                    "This PostgreSQL server has no pgvector extension. Install it, or use the pgvector/pgvector image."
                )
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            version = await conn.scalar(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'"))
        major, minor = (int(x) for x in str(version).split(".")[:2])
        if (major, minor) < (0, 7):
            raise DatabaseSetupError(f"pgvector {version} is too old: 0.7 or newer is needed.")

    @asynccontextmanager
    async def writer_lock(self) -> AsyncIterator[bool]:
        """Yields True if this process may change documents now, False if another one is doing so."""
        async with self.engine.connect() as conn:
            conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
            got = bool(await conn.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK_WRITER}))
            try:
                yield got
            finally:
                if got:
                    await conn.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK_WRITER})

    async def ping(self) -> bool:
        async with self.engine.connect() as conn:
            return await conn.scalar(text("SELECT 1")) == 1

    async def close(self) -> None:
        await self.engine.dispose()
