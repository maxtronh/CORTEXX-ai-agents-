import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "ai-engine"))

from worker import process_job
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
    finally:
        await engine.dispose()
