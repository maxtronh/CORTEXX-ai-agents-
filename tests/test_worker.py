import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "ai-engine"))

from redis.exceptions import RedisError

import worker
from worker import SAFE_FAILURE_MESSAGE, process_job, publish_pending_dead_letters, run_worker_once
from cortexx_core.persistence.postgres import (
    Base, JobRepository, ProjectRepository, make_engine, make_session_factory,
)


class FakeQueue:
    def __init__(self):
        self.acked = []
        self.dead_letters = []

    async def acknowledge(self, message_id):
        self.acked.append(message_id)
        return 1

    async def dead_letter(self, **kwargs):
        self.dead_letters.append(kwargs)
        return "0-1"


@pytest.mark.asyncio
async def test_worker_executes_data_quality_job_and_acknowledges_stream_message(tmp_path):
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'worker.db'}")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = make_session_factory(engine)
        async with factory() as session:
            project = await ProjectRepository(session).create(owner_id="worker-test", name="worker")
            job = await JobRepository(session).create(
                project_id=project.id, owner_id="worker-test", job_type="data_quality",
                idempotency_key="worker-success",
                payload={"records": [{"amount": 10}, {"amount": None}]},
            )
            job_id = job.id

        queue = FakeQueue()
        assert await process_job(
            session_factory=factory, queue=queue, worker_id="worker-test-1",
            job_id=job_id, message_id="0-1",
        )
        async with factory() as session:
            stored = await JobRepository(session).get_owned(job_id=job_id, owner_id="worker-test")
            assert stored.status == "completed"
            assert stored.progress == 100
            assert stored.result["workflow"] == "data_quality_v1"
            events = await JobRepository(session).list_events(
                job_id=job_id, owner_id="worker-test", after_id=0,
            )
            assert [event.event_type for event in events] == [
                "job.created", "job.started", "job.completed",
            ]
        assert queue.acked == ["0-1"]
        assert queue.dead_letters == []
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_worker_dead_letters_terminal_job_failure(tmp_path):
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'worker-failure.db'}")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = make_session_factory(engine)
        async with factory() as session:
            project = await ProjectRepository(session).create(owner_id="worker-test", name="worker-failure")
            job = await JobRepository(session).create(
                project_id=project.id, owner_id="worker-test", job_type="unknown",
                idempotency_key="worker-failure", max_attempts=1,
            )
            job_id = job.id

        queue = FakeQueue()
        assert await process_job(
            session_factory=factory, queue=queue, worker_id="worker-test-2",
            job_id=job_id, message_id="0-2",
        )
        async with factory() as session:
            stored = await JobRepository(session).get_owned(job_id=job_id, owner_id="worker-test")
            assert stored.status == "failed"
        assert queue.acked == ["0-2"]
        assert len(queue.dead_letters) == 1
        assert queue.dead_letters[0]["job_id"] == job_id
        assert queue.dead_letters[0]["error_message"] == SAFE_FAILURE_MESSAGE
        assert "Unsupported job type" not in queue.dead_letters[0]["error_message"]
    finally:
        await engine.dispose()



@pytest.mark.asyncio
async def test_expired_final_attempt_is_published_from_outbox(tmp_path):
    from datetime import timedelta
    from sqlalchemy import update
    from cortexx_core.persistence.postgres import Job, utcnow

    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'worker-outbox.db'}")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = make_session_factory(engine)
        async with factory() as session:
            project = await ProjectRepository(session).create(owner_id="worker-test", name="worker-outbox")
            job = await JobRepository(session).create(
                project_id=project.id, owner_id="worker-test", job_type="data_quality",
                idempotency_key="worker-outbox", max_attempts=1,
            )
            claimed = await JobRepository(session).claim_next(worker_id="worker-outbox", job_id=job.id)
            assert claimed is not None
            await session.execute(
                update(Job).where(Job.id == job.id).values(lease_expires_at=utcnow() - timedelta(seconds=1))
            )
            await session.commit()
            assert await JobRepository(session).claim_next(worker_id="worker-recovery") is None
            events = await JobRepository(session).list_events(
                job_id=job.id, owner_id="worker-test", after_id=0,
            )
            assert [event.event_type for event in events] == [
                "job.created", "job.started", "job.failed",
            ]

        queue = FakeQueue()
        assert await publish_pending_dead_letters(session_factory=factory, queue=queue) == 1
        assert queue.dead_letters[0]["job_id"] == job.id
        async with factory() as session:
            assert await JobRepository(session).list_dead_letter_candidates() == []
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_dead_letter_outbox_remains_pending_when_redis_publish_fails(tmp_path):
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'worker-outbox-retry.db'}")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = make_session_factory(engine)
        async with factory() as session:
            project = await ProjectRepository(session).create(owner_id="worker-test", name="worker-outbox-retry")
            job = await JobRepository(session).create(
                project_id=project.id, owner_id="worker-test", job_type="unknown",
                idempotency_key="worker-outbox-retry", max_attempts=1,
            )
            claimed = await JobRepository(session).claim_next(worker_id="worker-outbox", job_id=job.id)
            assert claimed is not None
            assert await JobRepository(session).fail(
                job_id=job.id, lease_token=claimed.lease_token,
                error_code="UNSUPPORTED", error_message=SAFE_FAILURE_MESSAGE,
            )

        class FailingQueue(FakeQueue):
            def __init__(self):
                super().__init__()
                self.fail_once = True

            async def dead_letter(self, **kwargs):
                if self.fail_once:
                    self.fail_once = False
                    raise RedisError("temporary Redis failure")
                return await super().dead_letter(**kwargs)

        queue = FailingQueue()
        assert await publish_pending_dead_letters(session_factory=factory, queue=queue) == 0
        async with factory() as session:
            assert len(await JobRepository(session).list_dead_letter_candidates()) == 1
        assert await publish_pending_dead_letters(session_factory=factory, queue=queue) == 1
        assert len(queue.dead_letters) == 1
    finally:
        await engine.dispose()



@pytest.mark.asyncio
async def test_scheduled_worker_uses_postgres_recovery_when_redis_is_unavailable(monkeypatch):
    class FakeEngine:
        def __init__(self):
            self.disposed = False

        async def dispose(self):
            self.disposed = True

    class FakeRedis:
        def __init__(self):
            self.closed = False

        async def aclose(self):
            self.closed = True

    class OfflineQueue:
        async def ping(self):
            raise RedisError("redis unavailable")

    engine = FakeEngine()
    redis = FakeRedis()
    queue = OfflineQueue()
    process = AsyncMock(return_value=True)
    publish = AsyncMock(return_value=0)
    monkeypatch.setattr(worker, "make_engine", lambda: engine)
    monkeypatch.setattr(worker, "make_session_factory", lambda _: "session-factory")
    monkeypatch.setattr(worker, "create_redis_client", lambda: redis)
    monkeypatch.setattr(worker, "QueueAdapter", lambda _: queue)
    monkeypatch.setattr(worker, "process_job", process)
    monkeypatch.setattr(worker, "publish_pending_dead_letters", publish)

    await run_worker_once()

    process.assert_awaited_once()
    assert process.await_args.kwargs["session_factory"] == "session-factory"
    assert process.await_args.kwargs["queue"] is queue
    assert process.await_args.kwargs["job_id"] is None
    assert process.await_args.kwargs["message_id"] is None
    publish.assert_awaited_once()
    assert redis.closed is True
    assert engine.disposed is True


@pytest.mark.asyncio
async def test_scheduled_worker_processes_one_pending_redis_message(monkeypatch):
    class FakeEngine:
        async def dispose(self):
            return None

    class FakeRedis:
        async def aclose(self):
            return None

    class PendingQueue:
        def __init__(self):
            self.read_called = False

        async def ping(self):
            return True

        async def ensure_group(self):
            return None

        async def claim_pending(self, **kwargs):
            assert kwargs["count"] == 1
            return [("0-7", {"job_id": "job-7"})]

        async def read_new(self, **kwargs):
            self.read_called = True
            return []

    engine = FakeEngine()
    redis = FakeRedis()
    queue = PendingQueue()
    process = AsyncMock(return_value=True)
    publish = AsyncMock(return_value=0)
    monkeypatch.setattr(worker, "make_engine", lambda: engine)
    monkeypatch.setattr(worker, "make_session_factory", lambda _: "session-factory")
    monkeypatch.setattr(worker, "create_redis_client", lambda: redis)
    monkeypatch.setattr(worker, "QueueAdapter", lambda _: queue)
    monkeypatch.setattr(worker, "process_job", process)
    monkeypatch.setattr(worker, "publish_pending_dead_letters", publish)

    await run_worker_once()

    process.assert_awaited_once()
    assert process.await_args.kwargs["job_id"] == "job-7"
    assert process.await_args.kwargs["message_id"] == "0-7"
    assert queue.read_called is False
    publish.assert_awaited_once()
