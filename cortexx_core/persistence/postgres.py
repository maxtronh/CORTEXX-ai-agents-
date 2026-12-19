from __future__ import annotations

import os
from datetime import datetime, timezone, timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)



class User(Base, TimestampMixin):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False, default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class RefreshSession(Base):
    __tablename__ = "refresh_sessions"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_refresh_sessions_token_hash"),
        Index("ix_refresh_sessions_user_active", "user_id", "revoked_at", "expires_at"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Project(Base, TimestampMixin):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    owner_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")


class Workspace(Base, TimestampMixin):
    __tablename__ = "workspaces"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")


class Job(Base, TimestampMixin):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("project_id", "idempotency_key", name="uq_jobs_project_idempotency"),
        Index("ix_jobs_project_status_created", "project_id", "status", "created_at"),
        Index("ix_jobs_status_lease_expires", "status", "lease_expires_at"),
        Index("ix_jobs_status_next_attempt", "status", "next_attempt_at"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    workspace_id: Mapped[str | None] = mapped_column(ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True)
    owner_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    job_type: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    idempotency_key: Mapped[str] = mapped_column(String(200), nullable=False)
    input_ref: Mapped[str | None] = mapped_column(String(512), nullable=True)
    result_ref: Mapped[str | None] = mapped_column(String(512), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lease_owner: Mapped[str | None] = mapped_column(String(128), nullable=True)
    lease_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dead_letter_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class JobEvent(Base):
    __tablename__ = "job_events"
    __table_args__ = (
        Index("ix_job_events_job_id_id", "job_id", "id"),
        Index("ix_job_events_owner_id_id", "owner_id", "id"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    owner_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class WorkbenchSession(Base, TimestampMixin):
    __tablename__ = "workbench_sessions"
    __table_args__ = (
        Index("ix_workbench_sessions_owner_updated", "owner_id", "updated_at"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="New chat")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")


class WorkbenchMessage(Base):
    __tablename__ = "workbench_messages"
    __table_args__ = (
        Index("ix_workbench_messages_session_created", "session_id", "created_at"),
        Index("ix_workbench_messages_owner_created", "owner_id", "created_at"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    session_id: Mapped[str] = mapped_column(ForeignKey("workbench_sessions.id", ondelete="CASCADE"), nullable=False)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Artifact(Base):
    __tablename__ = "artifacts"
    __table_args__ = (
        Index("ix_artifacts_owner_created", "owner_id", "created_at"),
        Index("ix_artifacts_project_created", "project_id", "created_at"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    filename: Mapped[str] = mapped_column(String(240), nullable=False)
    media_type: Mapped[str] = mapped_column(String(160), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class WorkflowRun(Base, TimestampMixin):
    __tablename__ = "workflow_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    graph_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    checkpoint_ref: Mapped[str | None] = mapped_column(String(512), nullable=True)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(120), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


def normalize_database_url(url: str) -> str:
    if url.startswith("postgres://"):
        return "postgresql+asyncpg://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://") and "+asyncpg" not in url:
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    if url.startswith("sqlite:///") and "+aiosqlite" not in url:
        return url.replace("sqlite:///", "sqlite+aiosqlite:///", 1)
    return url


def make_engine(database_url: str | None = None):
    url = normalize_database_url(database_url or os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./cortexx-dev.db"))
    return create_async_engine(url, pool_pre_ping=True)


def make_session_factory(engine):
    return async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


class ProjectRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, *, owner_id: str, name: str) -> Project:
        project = Project(owner_id=owner_id, name=name)
        self.session.add(project)
        await self.session.commit()
        await self.session.refresh(project)
        return project

    async def get_owned(self, *, project_id: str, owner_id: str) -> Project | None:
        result = await self.session.execute(
            select(Project).where(Project.id == project_id, Project.owner_id == owner_id)
        )
        return result.scalar_one_or_none()


class JobRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    def _record_event(self, job: Job, event_type: str, payload: dict[str, Any] | None = None) -> None:
        self.session.add(JobEvent(
            job_id=job.id,
            owner_id=job.owner_id,
            event_type=event_type,
            payload=payload or {},
        ))

    async def list_events(
        self, *, job_id: str, owner_id: str, after_id: int = 0, limit: int = 100,
    ) -> list[JobEvent]:
        bounded_limit = min(max(limit, 1), 500)
        result = await self.session.execute(
            select(JobEvent)
            .where(
                JobEvent.job_id == job_id,
                JobEvent.owner_id == owner_id,
                JobEvent.id > max(after_id, 0),
            )
            .order_by(JobEvent.id.asc())
            .limit(bounded_limit)
        )
        return list(result.scalars().all())

    async def get_by_idempotency_key(self, *, project_id: str, key: str) -> Job | None:
        result = await self.session.execute(
            select(Job).where(Job.project_id == project_id, Job.idempotency_key == key)
        )
        return result.scalar_one_or_none()

    async def create(self, *, project_id: str, owner_id: str, job_type: str,
                     idempotency_key: str, workspace_id: str | None = None,
                     payload: dict[str, Any] | None = None, max_attempts: int = 3) -> Job:
        if not 1 <= max_attempts <= 20:
            raise ValueError("max_attempts must be between 1 and 20")
        if payload is not None and not isinstance(payload, dict):
            raise ValueError("payload must be a JSON object")
        project = await ProjectRepository(self.session).get_owned(project_id=project_id, owner_id=owner_id)
        if project is None:
            raise LookupError("Project not found for owner")
        if workspace_id is not None:
            result = await self.session.execute(
                select(Workspace).where(
                    Workspace.id == workspace_id,
                    Workspace.project_id == project_id,
                    Workspace.owner_id == owner_id,
                )
            )
            if result.scalar_one_or_none() is None:
                raise LookupError("Workspace not found for owner/project")
        existing = await self.get_by_idempotency_key(project_id=project_id, key=idempotency_key)
        if existing:
            return existing
        job = Job(project_id=project_id, owner_id=owner_id, job_type=job_type,
                  idempotency_key=idempotency_key, workspace_id=workspace_id,
                  payload=payload or {}, max_attempts=max_attempts)
        self.session.add(job)
        try:
            await self.session.flush()
            self._record_event(job, "job.created", {"job_type": job_type})
            await self.session.commit()
        except IntegrityError:
            # Concurrent duplicate submissions race on the unique idempotency constraint.
            await self.session.rollback()
            existing = await self.get_by_idempotency_key(project_id=project_id, key=idempotency_key)
            if existing is None:
                raise
            return existing
        await self.session.refresh(job)
        return job

    async def get_owned(self, *, job_id: str, owner_id: str) -> Job | None:
        result = await self.session.execute(
            select(Job).where(Job.id == job_id, Job.owner_id == owner_id)
        )
        return result.scalar_one_or_none()


    async def claim_next(self, *, worker_id: str, lease_seconds: int = 60,
                         job_id: str | None = None) -> Job | None:
        """Atomically lease the oldest queued job or reclaim an expired running lease."""
        if not worker_id or len(worker_id) > 128:
            raise ValueError("worker_id must contain 1-128 characters")
        if not 5 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 5 and 3600")
        now = utcnow()
        expired = (Job.status == "running") & (Job.lease_expires_at <= now)
        # Final-attempt leases must become terminal instead of remaining stuck.
        expired_cancelled = await self.session.execute(
            select(Job).where(expired, Job.cancel_requested_at.is_not(None)).with_for_update(skip_locked=True)
        )
        for expired_job in expired_cancelled.scalars().all():
            expired_job.status = "cancelled"
            expired_job.completed_at = now
            expired_job.lease_owner = None
            expired_job.lease_token = None
            expired_job.lease_expires_at = None
            expired_job.updated_at = now
            self._record_event(expired_job, "job.cancelled", {"reason": "lease_expired"})

        expired_failed = await self.session.execute(
            select(Job).where(
                expired, Job.cancel_requested_at.is_(None),
                Job.attempt_count >= Job.max_attempts,
            ).with_for_update(skip_locked=True)
        )
        for expired_job in expired_failed.scalars().all():
            expired_job.status = "failed"
            expired_job.error_code = "LEASE_EXPIRED"
            expired_job.error_message = "Worker lease expired after the final attempt"
            expired_job.completed_at = now
            expired_job.lease_owner = None
            expired_job.lease_token = None
            expired_job.lease_expires_at = None
            expired_job.updated_at = now
            self._record_event(expired_job, "job.failed", {
                "reason": "lease_expired",
                "error_code": "LEASE_EXPIRED",
            })
        await self.session.commit()
        queued_ready = and_(
            Job.status == "queued",
            or_(Job.next_attempt_at.is_(None), Job.next_attempt_at <= now),
        )
        eligible = or_(queued_ready, expired & (Job.attempt_count < Job.max_attempts))
        candidate_filters = [Job.attempt_count < Job.max_attempts, eligible]
        if job_id is not None:
            candidate_filters.append(Job.id == job_id)
        candidate = await self.session.execute(
            select(Job.id).where(*candidate_filters)
            .order_by(Job.created_at, Job.id).limit(1).with_for_update(skip_locked=True)
        )
        job_id = candidate.scalar_one_or_none()
        if job_id is None:
            return None
        token = str(uuid4())
        claimed = await self.session.execute(
            update(Job).where(Job.id == job_id, Job.attempt_count < Job.max_attempts, eligible)
            .values(
                status="running", attempt_count=Job.attempt_count + 1,
                lease_owner=worker_id, lease_token=token,
                lease_expires_at=now + timedelta(seconds=lease_seconds),
                heartbeat_at=now, started_at=now, next_attempt_at=None, updated_at=now,
            ).returning(Job.id)
        )
        claimed_id = claimed.scalar_one_or_none()
        claimed_job = await self.session.get(Job, claimed_id) if claimed_id else None
        if claimed_job is not None:
            self._record_event(claimed_job, "job.started", {
                "worker_id": worker_id,
                "attempt": claimed_job.attempt_count,
            })
        await self.session.commit()
        return await self.session.get(Job, claimed_id) if claimed_id else None

    async def heartbeat(self, *, job_id: str, lease_token: str, lease_seconds: int = 60,
                        progress: int | None = None) -> bool:
        if not 5 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 5 and 3600")
        if progress is not None and not 0 <= progress <= 100:
            raise ValueError("progress must be between 0 and 100")
        now = utcnow()
        result = await self.session.execute(
            select(Job).where(
                Job.id == job_id,
                Job.status == "running",
                Job.lease_token == lease_token,
                Job.lease_expires_at > now,
            ).with_for_update()
        )
        job = result.scalar_one_or_none()
        if job is None:
            return False
        job.heartbeat_at = now
        job.lease_expires_at = now + timedelta(seconds=lease_seconds)
        job.updated_at = now
        if progress is not None and job.progress != progress:
            job.progress = progress
            self._record_event(job, "job.progress", {"progress": progress})
        await self.session.commit()
        return True

    async def finish(self, *, job_id: str, lease_token: str,
                     result_payload: dict[str, Any]) -> str | None:
        """Atomically choose completed vs cancelled at the terminal transition."""
        now = utcnow()
        selected = await self.session.execute(
            select(Job).where(
                Job.id == job_id,
                Job.status == "running",
                Job.lease_token == lease_token,
            ).with_for_update()
        )
        job = selected.scalar_one_or_none()
        if job is None or job.lease_expires_at is None:
            return None
        lease_expires_at = job.lease_expires_at
        if lease_expires_at.tzinfo is None:
            lease_expires_at = lease_expires_at.replace(tzinfo=timezone.utc)
        if lease_expires_at <= now:
            return None

        cancelled = job.cancel_requested_at is not None
        job.status = "cancelled" if cancelled else "completed"
        if not cancelled:
            job.progress = 100
            job.result = result_payload
            job.error_code = None
            job.error_message = None
        else:
            job.error_code = "CANCELLED"
            job.error_message = "Cancellation acknowledged by worker"
        job.completed_at = now
        job.lease_owner = None
        job.lease_token = None
        job.lease_expires_at = None
        job.updated_at = now
        self._record_event(job, "job.cancelled" if cancelled else "job.completed", {
            "status": job.status,
        })
        await self.session.commit()
        await self.session.refresh(job)
        return job.status

    async def complete(self, *, job_id: str, lease_token: str,
                       result_payload: dict[str, Any]) -> bool:
        return await self.finish(
            job_id=job_id, lease_token=lease_token, result_payload=result_payload,
        ) == "completed"

    async def list_dead_letter_candidates(self, *, limit: int = 100) -> list[Job]:
        bounded_limit = min(max(limit, 1), 500)
        result = await self.session.execute(
            select(Job).where(
                Job.status == "failed",
                Job.error_code.is_not(None),
                Job.dead_letter_published_at.is_(None),
            ).order_by(Job.completed_at, Job.id).limit(bounded_limit)
        )
        return list(result.scalars().all())

    async def mark_dead_letter_published(self, *, job_id: str) -> bool:
        result = await self.session.execute(
            update(Job).where(
                Job.id == job_id,
                Job.status == "failed",
                Job.dead_letter_published_at.is_(None),
            ).values(dead_letter_published_at=utcnow(), updated_at=utcnow())
        )
        await self.session.commit()
        return result.rowcount == 1

    async def fail(self, *, job_id: str, lease_token: str, error_code: str,
                   error_message: str | None = None, retry_delay_seconds: int = 0) -> bool:
        if not 0 <= retry_delay_seconds <= 3600:
            raise ValueError("retry_delay_seconds must be between 0 and 3600")
        now = utcnow()
        result = await self.session.execute(
            select(Job).where(Job.id == job_id, Job.status == "running",
                              Job.lease_token == lease_token, Job.lease_expires_at > utcnow()).with_for_update()
        )
        job = result.scalar_one_or_none()
        if job is None:
            return False
        retry = job.attempt_count < job.max_attempts and job.cancel_requested_at is None
        job.status = "queued" if retry else (
            "cancelled" if job.cancel_requested_at is not None else "failed"
        )
        job.error_code = error_code[:100]
        job.error_message = error_message[:4000] if error_message else None
        job.lease_owner = None
        job.lease_token = None
        job.lease_expires_at = None
        job.updated_at = now
        job.next_attempt_at = now + timedelta(seconds=retry_delay_seconds) if retry else None
        if not retry:
            job.completed_at = now
        event_type = "job.retry_scheduled" if retry else (
            "job.cancelled" if job.cancel_requested_at is not None else "job.failed"
        )
        self._record_event(job, event_type, {
            "status": job.status,
            "attempt": job.attempt_count,
            "error_code": job.error_code,
            "next_attempt_at": job.next_attempt_at.isoformat() if job.next_attempt_at else None,
        })
        await self.session.commit()
        return True

    async def is_cancel_requested(self, *, job_id: str, lease_token: str) -> bool:
        result = await self.session.execute(
            select(Job.cancel_requested_at).where(
                Job.id == job_id, Job.status == "running", Job.lease_token == lease_token,
            )
        )
        return result.scalar_one_or_none() is not None

    async def request_cancel(self, *, job_id: str, owner_id: str) -> Job | None:
        now = utcnow()
        result = await self.session.execute(
            select(Job).where(Job.id == job_id, Job.owner_id == owner_id).with_for_update()
        )
        job = result.scalar_one_or_none()
        if job is None:
            return None
        if job.status == "queued":
            job.status = "cancelled"
            job.completed_at = now
        elif job.status == "running":
            job.cancel_requested_at = now
        job.updated_at = now
        if job.status == "cancelled":
            self._record_event(job, "job.cancelled", {"status": job.status})
        elif job.status == "running":
            self._record_event(job, "job.cancel_requested", {"status": job.status})
        await self.session.commit()
        await self.session.refresh(job)
        return job
