import pytest
from datetime import timedelta
from sqlalchemy import update

from cortexx_core.persistence.postgres import Base, Job, JobRepository, ProjectRepository, make_engine, make_session_factory, utcnow


@pytest.mark.asyncio
async def test_project_ownership_and_job_idempotency():
    engine = make_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = make_session_factory(engine)
        async with factory() as session:
            project = await ProjectRepository(session).create(owner_id="user-a", name="demo")
            assert await ProjectRepository(session).get_owned(project_id=project.id, owner_id="user-b") is None
            assert (await ProjectRepository(session).get_owned(project_id=project.id, owner_id="user-a")).id == project.id
            jobs = JobRepository(session)
            with pytest.raises(LookupError):
                await jobs.create(project_id=project.id, owner_id="user-b", job_type="profile", idempotency_key="forbidden")
            first = await jobs.create(project_id=project.id, owner_id="user-a", job_type="profile", idempotency_key="request-1", payload={"records": [{"x": 1}]})
            second = await jobs.create(project_id=project.id, owner_id="user-a", job_type="profile", idempotency_key="request-1")
            assert first.id == second.id
            assert await jobs.get_owned(job_id=first.id, owner_id="user-b") is None
    finally:
        await engine.dispose()



@pytest.mark.asyncio
async def test_durable_job_claim_heartbeat_and_completion():
    engine = make_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = make_session_factory(engine)
        async with factory() as session:
            project = await ProjectRepository(session).create(owner_id="user-a", name="durable")
            repo = JobRepository(session)
            job = await repo.create(
                project_id=project.id, owner_id="user-a", job_type="profile",
                idempotency_key="durable-1", payload={"dataset": "sample"}, max_attempts=2,
            )
            assert job.payload == {"dataset": "sample"}
            claimed = await repo.claim_next(worker_id="worker-1", lease_seconds=30)
            assert claimed is not None
            assert claimed.id == job.id
            assert claimed.status == "running"
            assert claimed.attempt_count == 1
            assert await repo.heartbeat(job_id=job.id, lease_token=claimed.lease_token, progress=40)
            assert not await repo.complete(job_id=job.id, lease_token="wrong-token", result_payload={})
            assert await repo.complete(
                job_id=job.id, lease_token=claimed.lease_token, result_payload={"rows": 12},
            )
            completed = await repo.get_owned(job_id=job.id, owner_id="user-a")
            assert completed.status == "completed"
            assert completed.progress == 100
            assert completed.result == {"rows": 12}
            assert await repo.claim_next(worker_id="worker-2") is None
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_durable_job_retries_then_dead_letters_and_cancel_is_owner_scoped():
    engine = make_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = make_session_factory(engine)
        async with factory() as session:
            project = await ProjectRepository(session).create(owner_id="user-a", name="retry")
            repo = JobRepository(session)
            job = await repo.create(
                project_id=project.id, owner_id="user-a", job_type="profile",
                idempotency_key="retry-1", max_attempts=2,
            )
            first = await repo.claim_next(worker_id="worker-1")
            assert first and first.id == job.id
            assert await repo.fail(job_id=job.id, lease_token=first.lease_token, error_code="TEMP")
            second = await repo.claim_next(worker_id="worker-2")
            assert second and second.attempt_count == 2
            assert await repo.fail(job_id=job.id, lease_token=second.lease_token, error_code="FATAL")
            failed = await repo.get_owned(job_id=job.id, owner_id="user-a")
            assert failed.status == "failed"
            assert failed.error_code == "FATAL"
            assert await repo.request_cancel(job_id=job.id, owner_id="other-user") is None
            queued = await repo.create(
                project_id=project.id, owner_id="user-a", job_type="profile",
                idempotency_key="cancel-1",
            )
            cancelled = await repo.request_cancel(job_id=queued.id, owner_id="user-a")
            assert cancelled and cancelled.status == "cancelled"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_expired_lease_is_reclaimed_then_terminalized_after_attempt_limit():
    engine = make_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = make_session_factory(engine)
        async with factory() as session:
            project = await ProjectRepository(session).create(owner_id="user-a", name="lease-recovery")
            repo = JobRepository(session)
            job = await repo.create(
                project_id=project.id, owner_id="user-a", job_type="profile",
                idempotency_key="lease-recovery", max_attempts=2,
            )
            first = await repo.claim_next(worker_id="worker-1", lease_seconds=5)
            assert first and first.id == job.id
            await session.execute(
                update(Job).where(Job.id == job.id).values(lease_expires_at=utcnow() - timedelta(seconds=1))
            )
            await session.commit()

            second = await repo.claim_next(worker_id="worker-2", lease_seconds=5)
            assert second and second.id == job.id
            assert second.attempt_count == 2
            await session.execute(
                update(Job).where(Job.id == job.id).values(lease_expires_at=utcnow() - timedelta(seconds=1))
            )
            await session.commit()

            assert await repo.claim_next(worker_id="worker-3", lease_seconds=5) is None
            terminal = await repo.get_owned(job_id=job.id, owner_id="user-a")
            assert terminal.status == "failed"
            assert terminal.error_code == "LEASE_EXPIRED"
            assert terminal.lease_token is None
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_retry_backoff_defers_claim_until_scheduled_time():
    engine = make_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = make_session_factory(engine)
        async with factory() as session:
            project = await ProjectRepository(session).create(owner_id="user-a", name="backoff")
            repo = JobRepository(session)
            job = await repo.create(
                project_id=project.id, owner_id="user-a", job_type="data_quality",
                idempotency_key="backoff-1", max_attempts=3,
            )
            first = await repo.claim_next(worker_id="worker-a", job_id=job.id)
            assert first is not None
            assert await repo.fail(
                job_id=job.id, lease_token=first.lease_token,
                error_code="TRANSIENT", retry_delay_seconds=60,
            )
            assert await repo.claim_next(worker_id="worker-b", job_id=job.id) is None
            await session.execute(
                update(Job).where(Job.id == job.id).values(next_attempt_at=utcnow() - timedelta(seconds=1))
            )
            await session.commit()
            second = await repo.claim_next(worker_id="worker-b", job_id=job.id)
            assert second is not None
            assert second.attempt_count == 2
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_terminal_transition_honors_cancellation_atomically():
    engine = make_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = make_session_factory(engine)
        async with factory() as session:
            project = await ProjectRepository(session).create(owner_id="user-a", name="atomic-cancel")
            repo = JobRepository(session)
            job = await repo.create(
                project_id=project.id, owner_id="user-a", job_type="data_quality",
                idempotency_key="atomic-cancel-1",
            )
            claimed = await repo.claim_next(worker_id="worker-a", job_id=job.id)
            assert claimed is not None
            requested = await repo.request_cancel(job_id=job.id, owner_id="user-a")
            assert requested and requested.status == "running"
            terminal = await repo.finish(
                job_id=job.id, lease_token=claimed.lease_token,
                result_payload={"sensitive": "must-not-be-published"},
            )
            assert terminal == "cancelled"
            stored = await repo.get_owned(job_id=job.id, owner_id="user-a")
            assert stored.status == "cancelled"
            assert stored.result is None
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_dead_letter_outbox_tracks_terminal_failures_until_published():
    engine = make_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = make_session_factory(engine)
        async with factory() as session:
            project = await ProjectRepository(session).create(owner_id="user-a", name="dead-letter-outbox")
            repo = JobRepository(session)
            job = await repo.create(
                project_id=project.id, owner_id="user-a", job_type="unknown",
                idempotency_key="dead-letter-outbox-1", max_attempts=1,
            )
            claimed = await repo.claim_next(worker_id="worker-a", job_id=job.id)
            assert claimed is not None
            assert await repo.fail(
                job_id=job.id, lease_token=claimed.lease_token,
                error_code="UNSUPPORTED_JOB", error_message="safe failure",
            )
            pending = await repo.list_dead_letter_candidates()
            assert [item.id for item in pending] == [job.id]
            assert await repo.mark_dead_letter_published(job_id=job.id)
            assert await repo.list_dead_letter_candidates() == []
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_expired_final_lease_is_added_to_dead_letter_outbox():
    engine = make_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = make_session_factory(engine)
        async with factory() as session:
            project = await ProjectRepository(session).create(owner_id="user-a", name="expired-dead-letter")
            repo = JobRepository(session)
            job = await repo.create(
                project_id=project.id, owner_id="user-a", job_type="data_quality",
                idempotency_key="expired-dead-letter-1", max_attempts=1,
            )
            claimed = await repo.claim_next(worker_id="worker-a", job_id=job.id, lease_seconds=5)
            assert claimed is not None
            await session.execute(
                update(Job).where(Job.id == job.id).values(lease_expires_at=utcnow() - timedelta(seconds=1))
            )
            await session.commit()
            assert await repo.claim_next(worker_id="worker-b") is None
            pending = await repo.list_dead_letter_candidates()
            assert [item.error_code for item in pending] == ["LEASE_EXPIRED"]
    finally:
        await engine.dispose()
