import asyncio
import os
from uuid import uuid4

import pytest
from sqlalchemy import delete

from cortexx_core.persistence.postgres import (
    Job, JobRepository, Project, ProjectRepository, make_engine, make_session_factory,
)


@pytest.mark.asyncio
async def test_postgres_migrated_job_lifecycle_and_concurrent_claim():
    database_url = os.getenv("CORTEXX_POSTGRES_TEST_URL")
    if not database_url:
        pytest.skip("CORTEXX_POSTGRES_TEST_URL is not configured")
    engine = make_engine(database_url)
    factory = make_session_factory(engine)
    project_id = None
    try:
        async with factory() as session:
            project = await ProjectRepository(session).create(
                owner_id=f"ci-{uuid4()}", name="postgres-integration",
            )
            project_id = project.id
            job = await JobRepository(session).create(
                project_id=project.id, owner_id=project.owner_id,
                job_type="data_quality", idempotency_key=f"pg-{uuid4()}",
                payload={"records": [{"value": 1}]}, max_attempts=2,
            )
            job_id = job.id

        async def claim(worker_id: str):
            async with factory() as session:
                return await JobRepository(session).claim_next(worker_id=worker_id)

        first, second = await asyncio.gather(claim("pg-worker-a"), claim("pg-worker-b"))
        claimed = [item for item in (first, second) if item is not None]
        assert len(claimed) == 1
        assert claimed[0].id == job_id

        async with factory() as session:
            repo = JobRepository(session)
            assert await repo.heartbeat(
                job_id=job_id, lease_token=claimed[0].lease_token, progress=35,
            )
            assert await repo.complete(
                job_id=job_id, lease_token=claimed[0].lease_token,
                result_payload={"rows_processed": 1},
            )
            stored = await repo.get_owned(job_id=job_id, owner_id=claimed[0].owner_id)
            assert stored is not None
            assert stored.status == "completed"
            assert stored.progress == 100
            assert stored.result == {"rows_processed": 1}
    finally:
        if project_id:
            async with factory() as session:
                await session.execute(delete(Project).where(Project.id == project_id))
                await session.commit()
        await engine.dispose()
