"""Migrations, constraints, retention and the job runner."""

import asyncio
from datetime import timedelta

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from datafindr.jobs import JobFailed, JobRunner
from datafindr.models import (
    Base,
    Collection,
    CollectionItem,
    Dataset,
    Job,
    Search,
    Workspace,
    now,
)
from datafindr.pipeline import purge_expired


def test_migrations_match_the_models(db):
    with db.engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []


def test_foreign_keys_are_enforced(db):
    with pytest.raises(IntegrityError), db.session() as session:
        session.add(Search(workspace_id="missing", title="x", request={}))


def seed(db):
    with db.session() as session:
        session.add(Workspace(id="w", token_hash="h"))
        session.flush()
        for name in ("saved", "loose"):
            session.add(
                Dataset(
                    id=name,
                    provider="x",
                    external_id=name,
                    name=name,
                    record={},
                    last_fetched_at=now() - timedelta(days=400),
                )
            )
        session.add(Collection(id="c", workspace_id="w", name="c"))
        session.add(
            Search(
                id="old", workspace_id="w", title="old", request={}, created_at=now() - timedelta(days=200)
            )
        )
        session.add(Search(id="new", workspace_id="w", title="new", request={}))
        session.flush()
        session.add(CollectionItem(collection_id="c", dataset_id="saved"))


def test_retention_removes_old_searches_but_never_saved_datasets(db, settings):
    seed(db)
    removed = purge_expired(db, settings)
    assert removed["searches"] == 1 and removed["datasets"] == 1
    with db.session() as session:
        assert session.scalars(select(Search.id)).all() == ["new"]
        assert session.scalars(select(Dataset.id)).all() == ["saved"]


def test_deleting_a_workspace_removes_its_data_only(db):
    seed(db)
    with db.session() as session:
        session.delete(session.get(Workspace, "w"))
    with db.session() as session:
        assert not session.scalars(select(Search)).all() and not session.scalars(select(CollectionItem)).all()
        assert len(session.scalars(select(Dataset)).all()) == 2


async def finish(runner, job_id):
    for _ in range(400):
        with runner.db.session() as session:
            job = session.get(Job, job_id)
            if job.status not in ("queued", "running"):
                return job
        await asyncio.sleep(0.02)
    raise AssertionError(job.status)


async def test_jobs_are_idempotent_retry_and_fail_cleanly(db, settings):
    runs = []

    async def flaky(subject, report, options):
        runs.append(subject)
        report(0.5, "half")
        if len(runs) < 3:
            raise RuntimeError("boom")

    async def refuse(subject, report, options):
        raise JobFailed("Not possible.")

    runner = JobRunner(db, settings, {"flaky": flaky, "refuse": refuse})
    first, same = runner.enqueue("flaky", "a", None, "A"), runner.enqueue("flaky", "a", None, "A")
    assert first.id == same.id, "one live job per subject"
    runner.start()
    done = await finish(runner, first.id)
    assert (done.status, done.attempts, done.progress) == ("completed", 3, 1)
    assert runner.enqueue("flaky", "a", None, "A").id != first.id, "a finished job can run again"
    refused = await finish(runner, runner.enqueue("refuse", "b", None, "B").id)
    assert (refused.status, refused.error, refused.attempts) == ("failed", "Not possible.", 1)
    await runner.stop()


async def test_endless_crashes_stop_after_the_limit(db, settings):
    async def crash(subject, report, options):
        raise RuntimeError("boom")

    runner = JobRunner(db, settings, {"crash": crash})
    job = runner.enqueue("crash", "a", None, "A")
    runner.start()
    done = await finish(runner, job.id)
    assert done.status == "failed" and done.attempts == settings.job_max_attempts and "boom" not in done.error
    await runner.stop()


async def test_interrupted_job_resumes(db, settings):
    with db.session() as session:
        session.add(Job(id="j", kind="ok", subject_id="s", status="running", active_key="ok:s", attempts=1))
    seen = []

    async def ok(subject, report, options):
        seen.append(subject)

    runner = JobRunner(db, settings, {"ok": ok})
    runner.start()
    assert (await finish(runner, "j")).status == "completed" and seen == ["s"]
    await runner.stop()


async def test_job_timeout(db, settings):
    async def slow(subject, report, options):
        await asyncio.sleep(10)

    runner = JobRunner(db, settings.model_copy(update={"job_timeout_seconds": 0}), {"slow": slow})
    job = runner.enqueue("slow", "a", None, "A")
    runner.start()
    done = await finish(runner, job.id)
    assert done.status == "failed" and "too long" in done.error
    await runner.stop()
