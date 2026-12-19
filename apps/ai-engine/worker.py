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
from multi_agent_workflows import run_multi_agent_workflow

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("cortexx.worker")
LEASE_SECONDS = 60
HEARTBEAT_SECONDS = 15
RECLAIM_IDLE_MS = 30_000
RECOVERY_POLL_SECONDS = 5
DEAD_LETTER_POLL_SECONDS = 5
SAFE_FAILURE_MESSAGE = "Job execution failed after exhausting its attempts. See restricted worker logs using the job ID."


async def publish_pending_dead_letters(*, session_factory, queue: QueueAdapter, limit: int = 100) -> int:
    """Publish terminal failures from the PostgreSQL outbox using at-least-once delivery."""
    try:
        async with session_factory() as session:
            candidates = await JobRepository(session).list_dead_letter_candidates(limit=limit)
    except Exception:
        logger.exception("Could not read pending dead-letter outbox")
        return 0

    published = 0
    for job in candidates:
        try:
            await queue.dead_letter(
                job_id=job.id,
                job_type=job.job_type,
                error_code=job.error_code or "JOB_FAILED",
                error_message=SAFE_FAILURE_MESSAGE,
            )
        except RedisError:
            logger.exception("Could not publish dead-letter event for job %s", job.id)
            break
        try:
            async with session_factory() as session:
                await JobRepository(session).mark_dead_letter_published(job_id=job.id)
            published += 1
        except Exception:
            # The event may be published again after restart. Consumers should deduplicate by job_id.
            logger.exception("Dead-letter event published but outbox mark failed for job %s", job.id)
            break
    return published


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
        payload = job.payload or {}
        records = payload.get("records")
        if job.job_type == "data_quality":
            source_name = payload.get("source_name", "inline.json")
            result = await asyncio.to_thread(run_data_quality_workflow, records, source_name)
        elif job.job_type == "multi_agent":
            result = await asyncio.to_thread(
                run_multi_agent_workflow,
                records,
                table_name=payload.get("table_name", "generated_data"),
                dialect=payload.get("dialect", "sqlite"),
                chart_type=payload.get("chart_type", "auto"),
                title=payload.get("title", "Dataset Analysis"),
            )
        else:
            raise ValueError(f"Unsupported job type: {job.job_type}")

        stop_heartbeat.set()
        await asyncio.gather(heartbeat_task, return_exceptions=True)
        if heartbeat_lost.is_set():
            return False
        async with session_factory() as session:
            terminal_status = await JobRepository(session).finish(
                job_id=job.id, lease_token=job.lease_token, result_payload=result,
            )
        if terminal_status == "cancelled":
            logger.info("Cancelled job %s at atomic terminal transition", job.id)
            return True
        if terminal_status != "completed":
            logger.warning("Terminal transition rejected because lease is no longer valid: %s", job.id)
            return False
        logger.info("Completed job %s", job.id)
        return True
    except Exception as exc:
        logger.exception("Job %s failed with %s", job.id, type(exc).__name__)
        stop_heartbeat.set()
        await asyncio.gather(heartbeat_task, return_exceptions=True)
        retry_delay = min(300, 2 ** max(0, job.attempt_count - 1))
        try:
            async with session_factory() as session:
                repo = JobRepository(session)
                failed = await repo.fail(
                    job_id=job.id, lease_token=job.lease_token,
                    error_code=type(exc).__name__.upper()[:100],
                    error_message=SAFE_FAILURE_MESSAGE,
                    retry_delay_seconds=retry_delay,
                )
        except Exception:
            logger.exception("Could not persist failure state for job %s; lease recovery will retry", job.id)
            return False
        if failed:
            await publish_pending_dead_letters(session_factory=session_factory, queue=queue)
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
        last_recovery_poll = 0.0
        last_dead_letter_poll = 0.0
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
                    last_reclaim = time.monotonic()
                if not stop_event.is_set():
                    messages = await queue.read_new(consumer=worker_id, count=10, block_ms=1_000)
                    redis_available = True
            except RedisError:
                group_ready = False
                logger.exception("Redis unavailable; PostgreSQL recovery remains active")

            if stop_event.is_set():
                break
            for message_id, fields in messages:
                if stop_event.is_set():
                    break
                await process_job(
                    session_factory=session_factory, queue=queue,
                    worker_id=worker_id, job_id=fields.get("job_id"),
                    message_id=message_id,
                )

            now = time.monotonic()
            # Recovery is independent of Redis traffic so a busy stream cannot starve due jobs.
            if not stop_event.is_set() and now - last_recovery_poll >= RECOVERY_POLL_SECONDS:
                await process_job(
                    session_factory=session_factory, queue=queue,
                    worker_id=worker_id, job_id=None, message_id=None,
                )
                last_recovery_poll = time.monotonic()

            if not stop_event.is_set() and now - last_dead_letter_poll >= DEAD_LETTER_POLL_SECONDS:
                await publish_pending_dead_letters(session_factory=session_factory, queue=queue)
                last_dead_letter_poll = time.monotonic()

            if not redis_available and not stop_event.is_set():
                await asyncio.sleep(2)
    finally:
        logger.info("Worker %s shutting down", worker_id)
        await redis_client.aclose()
        await engine.dispose()


async def run_worker_once() -> None:
    """Process at most one durable job; suitable for a scheduled container job."""
    engine = make_engine()
    session_factory = make_session_factory(engine)
    redis_client = create_redis_client()
    queue = QueueAdapter(redis_client)
    worker_id = os.getenv("WORKER_ID") or f"worker-{uuid4().hex[:12]}"
    processed = False
    try:
        try:
            await queue.ping()
            await queue.ensure_group()
            pending = await queue.claim_pending(
                consumer=worker_id, min_idle_ms=RECLAIM_IDLE_MS, count=1,
            )
            if pending:
                message_id, fields = pending[0]
                await process_job(
                    session_factory=session_factory, queue=queue,
                    worker_id=worker_id, job_id=fields.get("job_id"),
                    message_id=message_id,
                )
                processed = True

            if not processed:
                messages = await queue.read_new(consumer=worker_id, count=1, block_ms=100)
                if messages:
                    message_id, fields = messages[0]
                    await process_job(
                        session_factory=session_factory, queue=queue,
                        worker_id=worker_id, job_id=fields.get("job_id"),
                        message_id=message_id,
                    )
                    processed = True
        except RedisError:
            logger.exception("Redis unavailable; scheduled worker will use PostgreSQL recovery")

        if not processed:
            # PostgreSQL remains the durable source of truth; Redis is only the fast notification path.
            await process_job(
                session_factory=session_factory, queue=queue,
                worker_id=worker_id, job_id=None, message_id=None,
            )
        await publish_pending_dead_letters(session_factory=session_factory, queue=queue)
    finally:
        await redis_client.aclose()
        await engine.dispose()


async def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="TIMELORE durable job worker")
    parser.add_argument(
        "--once",
        action="store_true",
        help="process at most one job and exit (for scheduled job runners)",
    )
    args = parser.parse_args()
    if args.once:
        await run_worker_once()
        return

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
