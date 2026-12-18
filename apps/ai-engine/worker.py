from __future__ import annotations

import asyncio
import logging
import os
import signal
import time
from uuid import uuid4

from redis.exceptions import RedisError

from cortexx_core.persistence.postgres import JobRepository, make_engine, make_session_factory
from cortexx_core.persistence.redis_adapters import QueueAdapter, create_redis_client
from workflows import run_data_quality_workflow

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("cortexx.worker")
LEASE_SECONDS = 60
HEARTBEAT_SECONDS = 15
RECLAIM_IDLE_MS = 30_000


async def process_job(
    *,
    session_factory,
    queue: QueueAdapter,
    worker_id: str,
    job_id: str | None,
    message_id: str | None,
) -> bool:
    try:
        async with session_factory() as session:
            job = await JobRepository(session).claim_next(
                worker_id=worker_id, lease_seconds=LEASE_SECONDS, job_id=job_id,
            )
    except Exception:
        logger.exception("Could not claim job %s", job_id or "<next queued>")
        return False
    if job is None:
        if message_id:
            try:
                await queue.acknowledge(message_id)
            except RedisError:
                logger.exception("Could not acknowledge duplicate message %s", message_id)
        return False

    stop_heartbeat = asyncio.Event()
    heartbeat_lost = asyncio.Event()

    async def heartbeat_loop() -> None:
        while not stop_heartbeat.is_set():
            try:
                await asyncio.wait_for(stop_heartbeat.wait(), timeout=HEARTBEAT_SECONDS)
                return
            except TimeoutError:
                pass
            try:
                async with session_factory() as heartbeat_session:
                    repo = JobRepository(heartbeat_session)
                    if await repo.is_cancel_requested(job_id=job.id, lease_token=job.lease_token):
                        # Keep the lease alive until the current non-interruptible workflow returns.
                        logger.info("Cancellation requested for job %s", job.id)
                    if not await repo.heartbeat(
                        job_id=job.id, lease_token=job.lease_token,
                        lease_seconds=LEASE_SECONDS, progress=10,
                    ):
                        heartbeat_lost.set()
                        logger.warning("Lease lost for job %s", job.id)
                        return
            except Exception:
                heartbeat_lost.set()
                logger.exception("Heartbeat failed for job %s", job.id)
                return

    heartbeat_task = asyncio.create_task(heartbeat_loop())
    try:
        if job.job_type != "data_quality":
            raise ValueError(f"Unsupported job type: {job.job_type}")
        payload = job.payload or {}
        records = payload.get("records")
        source_name = payload.get("source_name", "inline.json")
        result = await asyncio.to_thread(run_data_quality_workflow, records, source_name)

        stop_heartbeat.set()
        await asyncio.gather(heartbeat_task, return_exceptions=True)
        if heartbeat_lost.is_set():
            return False
        async with session_factory() as session:
            repo = JobRepository(session)
            if await repo.is_cancel_requested(job_id=job.id, lease_token=job.lease_token):
                cancelled = await repo.fail(
                    job_id=job.id, lease_token=job.lease_token,
                    error_code="CANCELLED", error_message="Cancellation acknowledged by worker",
                )
                if not cancelled:
                    logger.warning("Cancellation acknowledgement rejected for job %s", job.id)
                    return False
                logger.info("Cancelled job %s", job.id)
                return True
            completed = await repo.complete(
                job_id=job.id, lease_token=job.lease_token, result_payload=result,
            )
            if not completed:
                logger.warning("Completion rejected because lease is no longer valid: %s", job.id)
                return False
        logger.info("Completed job %s", job.id)
        return True
    except Exception as exc:
        logger.exception("Job %s failed", job.id)
        stop_heartbeat.set()
        await asyncio.gather(heartbeat_task, return_exceptions=True)
        retry_delay = min(300, 2 ** max(0, job.attempt_count - 1))
        async with session_factory() as session:
            repo = JobRepository(session)
            failed = await repo.fail(
                job_id=job.id, lease_token=job.lease_token,
                error_code=type(exc).__name__.upper()[:100],
                error_message=str(exc), retry_delay_seconds=retry_delay,
            )
            latest = await repo.get_owned(job_id=job.id, owner_id=job.owner_id)
        if failed and latest and latest.status == "failed":
            try:
                await queue.dead_letter(
                    job_id=job.id, job_type=job.job_type,
                    error_code=latest.error_code or "JOB_FAILED",
                    error_message=latest.error_message or "Job exhausted its attempts",
                )
            except RedisError:
                logger.exception("Could not publish dead-letter event for job %s", job.id)
        return failed
    finally:
        stop_heartbeat.set()
        if not heartbeat_task.done():
            await asyncio.gather(heartbeat_task, return_exceptions=True)
        if message_id:
            try:
                await queue.acknowledge(message_id)
            except RedisError:
                logger.exception("Could not acknowledge Redis message %s", message_id)


async def run_worker(stop_event: asyncio.Event) -> None:
    engine = make_engine()
    session_factory = make_session_factory(engine)
    redis_client = create_redis_client()
    queue = QueueAdapter(redis_client)
    worker_id = os.getenv("WORKER_ID") or f"worker-{uuid4().hex[:12]}"
    try:
        logger.info("Worker %s starting; consumer group=%s", worker_id, queue.group)
        last_reclaim = 0.0
        group_ready = False
        while not stop_event.is_set():
            now = time.monotonic()
            messages = []
            redis_available = False
            try:
                if not group_ready:
                    await queue.ping()
                    await queue.ensure_group()
                    group_ready = True
                if now - last_reclaim >= 30:
                    pending = await queue.claim_pending(
                        consumer=worker_id, min_idle_ms=RECLAIM_IDLE_MS, count=10,
                    )
                    for message_id, fields in pending:
                        if stop_event.is_set():
                            break
                        await process_job(
                            session_factory=session_factory, queue=queue,
                            worker_id=worker_id, job_id=fields.get("job_id"),
                            message_id=message_id,
                        )
                    last_reclaim = now
                messages = await queue.read_new(consumer=worker_id, count=10, block_ms=5_000)
                redis_available = True
            except RedisError:
                group_ready = False
                logger.exception("Redis unavailable; falling back to PostgreSQL polling")

            if messages:
                for message_id, fields in messages:
                    if stop_event.is_set():
                        break
                    await process_job(
                        session_factory=session_factory, queue=queue,
                        worker_id=worker_id, job_id=fields.get("job_id"),
                        message_id=message_id,
                    )
            else:
                # PostgreSQL polling is the recovery path if Redis is down or an event was lost.
                await process_job(
                    session_factory=session_factory, queue=queue,
                    worker_id=worker_id, job_id=None, message_id=None,
                )
                if not redis_available:
                    await asyncio.sleep(5)
    finally:
        logger.info("Worker %s shutting down", worker_id)
        await redis_client.aclose()
        await engine.dispose()


async def main() -> None:
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass
    await run_worker(stop_event)


if __name__ == "__main__":
    asyncio.run(main())
