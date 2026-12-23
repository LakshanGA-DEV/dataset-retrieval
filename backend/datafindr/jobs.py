"""Background jobs stored in the database, so they survive a restart.

A worker claims a queued job with one conditional UPDATE, which makes a claim safe even with several
app processes. A running job refreshes a heartbeat; when that goes stale the job is queued again.
"""

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from functools import partial
from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.exc import IntegrityError

from .config import Settings
from .db import Database
from .models import Job, now

log = logging.getLogger(__name__)
Report = Callable[[float, str], None]
Handler = Callable[[str, Report, dict[str, Any]], Awaitable[None]]
STALE_AFTER = timedelta(seconds=60)
HEARTBEAT = 10
ACTIVE = ("queued", "running")


class JobFailed(Exception):
    """A final failure with a user-safe message. It is not retried."""


class JobRunner:
    def __init__(self, db: Database, settings: Settings, handlers: dict[str, Handler]) -> None:
        self.db, self.settings, self.handlers = db, settings, handlers
        self._wake = asyncio.Event()
        self._running: dict[str, asyncio.Task[None]] = {}
        self._loop_task: asyncio.Task[None] | None = None
        self.on_failure: Callable[[Job], None] | None = None

    # ------------------------------------------------------------------ public API
    def enqueue(
        self,
        kind: str,
        subject_id: str,
        workspace_id: str | None,
        label: str,
        options: dict[str, Any] | None = None,
    ) -> Job:
        """Queues a job, or returns the live job for the same subject (idempotent)."""
        key = f"{kind}:{subject_id}"
        for _ in range(3):
            with self.db.session() as session:
                live = session.scalar(select(Job).where(Job.active_key == key))
                if live:
                    return live
            try:
                with self.db.session() as session:
                    job = Job(
                        kind=kind,
                        subject_id=subject_id,
                        workspace_id=workspace_id,
                        label=label[:300],
                        active_key=key,
                        options=options,
                    )
                    session.add(job)
                self._wake.set()
                return job
            except IntegrityError:  # another request queued it in between
                continue
        raise RuntimeError("could not queue the job")

    def cancel(self, job_id: str) -> bool:
        with self.db.session() as session:
            job = session.get(Job, job_id)
            if not job or job.status not in ACTIVE:
                return False
            job.cancel_requested = True
            if job.status == "queued":
                self._end(job, "cancelled")
        if task := self._running.get(job_id):
            task.cancel()
        return True

    def recover(self, everything: bool = False) -> int:
        """Queues interrupted jobs again. `everything` is for start-up of a single process."""
        with self.db.session() as session:
            jobs = session.scalars(select(Job).where(Job.status == "running")).all()
            count = 0
            for job in jobs:
                if job.id in self._running:
                    continue
                if not everything and job.heartbeat_at and job.heartbeat_at > now() - STALE_AFTER:
                    continue
                if job.attempts >= self.settings.job_max_attempts:
                    self._end(job, "failed", "It was interrupted too many times.")
                    if self.on_failure:
                        self.on_failure(job)
                else:
                    job.status, job.stage = "queued", "Resuming after a restart"
                    count += 1
        if count:
            log.info("jobs recovered", extra={"count": count})
            self._wake.set()
        return count

    def start(self) -> None:
        self.recover(everything=True)
        self._loop_task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        """Stops without cancelling the work for good: running jobs resume on the next start."""
        tasks = [t for t in [self._loop_task, *self._running.values()] if t]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def wait_idle(self) -> None:
        """Waits until nothing is queued or running (used by tests and the evaluation script)."""
        while True:
            with self.db.session() as session:
                if not session.scalar(select(Job.id).where(Job.status.in_(ACTIVE)).limit(1)):
                    return
            await asyncio.sleep(0.02)

    # ------------------------------------------------------------------ worker
    async def _loop(self) -> None:
        idle = 0
        while True:
            try:
                while len(self._running) < self.settings.worker_concurrency and (job_id := self._claim()):
                    task = asyncio.create_task(self._run(job_id))
                    self._running[job_id] = task
                    task.add_done_callback(partial(self._finished, job_id))
                idle += 1
                if idle % 30 == 0:
                    self.recover()
            except Exception:
                log.exception("job loop error")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), 1.0)
            self._wake.clear()

    def _finished(self, job_id: str, _task: object) -> None:
        self._running.pop(job_id, None)
        self._wake.set()

    def _claim(self) -> str | None:
        with self.db.session() as session:
            job_id = session.scalar(
                select(Job.id).where(Job.status == "queued").order_by(Job.created_at).limit(1)
            )
            if not job_id:
                return None
            claimed = session.execute(
                update(Job)
                .where(Job.id == job_id, Job.status == "queued")
                .values(status="running", started_at=now(), heartbeat_at=now(), attempts=Job.attempts + 1)
            )
            return job_id if cast(CursorResult[Any], claimed).rowcount == 1 else None

    async def _run(self, job_id: str) -> None:
        with self.db.session() as session:
            job = session.get(Job, job_id)
            assert job is not None
            kind, subject, attempts, options = job.kind, job.subject_id, job.attempts, job.options or {}

        def report(share: float, stage: str) -> None:
            with self.db.session() as session:
                session.execute(
                    update(Job)
                    .where(Job.id == job_id)
                    .values(progress=round(share, 3), stage=stage[:120], heartbeat_at=now())
                )

        async def beat() -> None:
            while True:
                await asyncio.sleep(HEARTBEAT)
                with self.db.session() as session:
                    session.execute(update(Job).where(Job.id == job_id).values(heartbeat_at=now()))

        heart = asyncio.create_task(beat())
        error: str | None = None
        retry = False
        try:
            async with asyncio.timeout(self.settings.job_timeout_seconds):
                await self.handlers[kind](subject, report, options)
        except asyncio.CancelledError:
            with self.db.session() as session:
                job = session.get(Job, job_id)
                if job and job.cancel_requested:
                    self._end(job, "cancelled")
                    if self.on_failure:
                        self.on_failure(job)
                elif job:  # shutdown: hand the job back
                    job.status, job.attempts = "queued", max(0, job.attempts - 1)
            raise
        except JobFailed as problem:
            error = str(problem)
        except TimeoutError:
            error = "It took too long and was stopped."
        except Exception:
            log.exception("job crashed", extra={"job": job_id, "kind": kind})
            error, retry = "An unexpected problem stopped the job.", attempts < self.settings.job_max_attempts
        finally:
            heart.cancel()
        with self.db.session() as session:
            job = session.get(Job, job_id)
            if not job:
                return
            if retry:
                job.status, job.stage = "queued", "Trying again"
            elif error:
                self._end(job, "failed", error)
                if self.on_failure:
                    self.on_failure(job)
            else:
                job.progress = 1
                self._end(job, "completed")
        log.info("job finished", extra={"job": job_id, "kind": kind, "error": error, "retry": retry})

    @staticmethod
    def _end(job: Job, status: str, error: str | None = None) -> None:
        job.status, job.error, job.finished_at, job.active_key = status, error, now(), None
        job.stage = {"completed": "Finished", "failed": "Stopped", "cancelled": "Cancelled"}[status]
