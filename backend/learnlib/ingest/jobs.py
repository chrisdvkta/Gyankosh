"""Background work started from the web interface: one job at a time, with its progress in the database."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import ColumnElement, cast, func, insert, select, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import SQLAlchemyError

from learnlib.db.models import Job
from learnlib.db.session import DB_ERRORS
from learnlib.errors import Busy, LibraryError
from learnlib.ingest.pipeline import Progress
from learnlib.library import Library
from learnlib.text import truncate
from learnlib.topics import refresh_if_stale

log = logging.getLogger(__name__)

ACTIVE = ("queued", "running")
MAX_QUEUED = 50
MARK_ATTEMPTS, MARK_PAUSE_SECONDS = 60, 5.0
INTERRUPTED = "The program was stopped before this finished. Start it again: what is already done is kept."

Work = Callable[[Progress], Awaitable[None]]


@dataclass
class _Entry:
    job_id: UUID
    collection_id: UUID
    work: Work
    cleanup: Callable[[], None] | None


class JobRunner:
    def __init__(self, library: Library):
        self.library = library
        self._queue: asyncio.Queue[_Entry] = asyncio.Queue()
        self._task: asyncio.Task[None] | None = None
        self._unfinished: set[UUID] = set()  # jobs of this process whose end is not recorded yet

    async def start(self) -> None:
        async with self.library.db.writer_lock() as free:
            if free:  # otherwise another process is working on them
                await self._mark_interrupted()
        self._task = asyncio.create_task(self._run(), name="jobs")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        while not self._queue.empty():
            self._clean_up(self._queue.get_nowait())
        try:
            if self._unfinished:  # another process may be working on jobs of its own
                await self._mark_interrupted(Job.id.in_(self._unfinished))
                self._unfinished.clear()
        except DB_ERRORS:
            log.warning("could not mark unfinished jobs; this happens at the next start")

    async def submit(
        self, kind: str, collection_id: UUID, work: Work, cleanup: Callable[[], None] | None = None
    ) -> UUID:
        if self._queue.qsize() >= MAX_QUEUED:
            raise Busy("Too many imports are waiting. Try again when some have finished.")
        async with self.library.db.session.begin() as session:
            job_id = await session.scalar(insert(Job).values(kind=kind, collection_id=collection_id).returning(Job.id))
        self._unfinished.add(job_id)
        self._queue.put_nowait(_Entry(job_id, collection_id, work, cleanup))
        return job_id

    async def is_active(self, collection_id: UUID) -> bool:
        async with self.library.db.session() as session:
            statement = select(Job.id).where(Job.collection_id == collection_id, Job.status.in_(ACTIVE)).limit(1)
            return await session.scalar(statement) is not None

    async def _run(self) -> None:
        while True:
            entry = await self._queue.get()
            try:
                await self._execute(entry)
                self._unfinished.discard(entry.job_id)
            except Exception:  # whatever it is, the next job must still run
                if (task := asyncio.current_task()) and task.cancelling():
                    # Letting go of a broken connection replaced the cancellation with an error of its own.
                    raise asyncio.CancelledError from None
                log.exception("the database failed during job %s", entry.job_id)
                await self._mark_failed(entry.job_id)
            finally:
                self._clean_up(entry)

    async def _execute(self, entry: _Entry) -> None:
        async def save(progress: Progress) -> None:
            await self._save(
                entry.job_id, total=progress.total, done=progress.done, current=progress.current,
                added=progress.added, updated=progress.updated, unchanged=progress.unchanged,
                removed=progress.removed, errors=progress.errors, warnings=progress.warnings,
            )  # fmt: skip

        progress = Progress(on_change=save)
        failed = False
        while True:
            async with self.library.db.writer_lock() as mine:
                if mine:
                    await self._save(entry.job_id, status="running")
                    try:
                        await entry.work(progress)
                    except LibraryError as error:
                        failed = True
                        progress.errors.append(_problem(error.message, progress.current))
                    except DB_ERRORS:
                        raise
                    except Exception:
                        log.exception("job %s failed", entry.job_id)
                        failed = True
                        progress.errors.append(_problem("Something went wrong. See the log.", progress.current))
                    await self._refresh_topics(entry.collection_id)
                    break
            await asyncio.sleep(1)  # the command line is ingesting; stay queued until it is done
        progress.current = None
        await save(progress)
        status = "failed" if failed or progress.nothing_worked else "done"
        await self._save(entry.job_id, status=status, finished_at=func.now())

    async def _refresh_topics(self, collection_id: UUID) -> None:
        try:
            await refresh_if_stale(self.library, collection_id)
        except Exception:
            log.exception("topics could not be refreshed")  # they stay marked as stale

    async def _save(self, job_id: UUID, **values: object) -> None:
        async with self.library.db.session.begin() as session:
            await session.execute(update(Job).where(Job.id == job_id).values(**values))

    async def _mark_failed(self, job_id: UUID) -> None:
        """Keeps trying for a while: a job that looks active for ever could never be cleared away."""
        problem = [_problem("The database stopped answering. Start it again: what is already done is kept.")]
        for _ in range(MARK_ATTEMPTS):
            try:
                await self._save(job_id, status="failed", current=None, errors=problem, finished_at=func.now())
                self._unfinished.discard(job_id)
                return
            except (SQLAlchemyError, *DB_ERRORS):
                await asyncio.sleep(MARK_PAUSE_SECONDS)
        log.warning("could not record the end of job %s; this happens at the next start", job_id)

    async def _mark_interrupted(self, *which: ColumnElement[bool]) -> None:
        async with self.library.db.session.begin() as session:
            await session.execute(
                update(Job)
                .where(Job.status.in_(ACTIVE), *which)
                .values(
                    status="failed",
                    current=None,
                    finished_at=func.now(),
                    errors=Job.errors.op("||")(cast([_problem(INTERRUPTED)], JSONB)),
                )
            )

    @staticmethod
    def _clean_up(entry: _Entry) -> None:
        if entry.cleanup is not None:
            try:
                entry.cleanup()
            except OSError:
                log.warning("could not delete temporary files", exc_info=True)


def _problem(message: str, item: str | None = None) -> dict[str, str]:
    return {"item": truncate(item or "", 200), "message": message}
