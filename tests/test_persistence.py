import pytest

from cortexx_core.persistence.postgres import Base, JobRepository, ProjectRepository, make_engine, make_session_factory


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
            first = await jobs.create(project_id=project.id, owner_id="user-a", job_type="profile", idempotency_key="request-1")
            second = await jobs.create(project_id=project.id, owner_id="user-a", job_type="profile", idempotency_key="request-1")
            assert first.id == second.id
            assert await jobs.get_owned(job_id=first.id, owner_id="user-b") is None
    finally:
        await engine.dispose()
