import os
from uuid import uuid4

import pytest
from redis.asyncio import Redis

from cortexx_core.persistence.redis_adapters import QueueAdapter


@pytest.mark.asyncio
async def test_live_redis_stream_group_reclaims_pending_and_dead_letters():
    redis_url = os.getenv("CORTEXX_REDIS_TEST_URL")
    if not redis_url:
        pytest.skip("CORTEXX_REDIS_TEST_URL is not configured")
    client = Redis.from_url(redis_url, decode_responses=True)
    suffix = uuid4().hex
    stream = f"ci:cortexx:jobs:{suffix}"
    dead_stream = f"ci:cortexx:jobs:dead:{suffix}"
    queue = QueueAdapter(
        client, stream=stream, dead_letter_stream=dead_stream,
        group=f"ci-workers-{suffix}",
    )
    try:
        await queue.ensure_group()
        message_id = await queue.enqueue(job_id="integration-job", job_type="data_quality")
        fresh = await queue.read_new(consumer="consumer-a", count=1, block_ms=100)
        assert len(fresh) == 1
        assert fresh[0][0] == message_id

        reclaimed = await queue.claim_pending(
            consumer="consumer-b", min_idle_ms=0, count=1,
        )
        assert len(reclaimed) == 1
        assert reclaimed[0][0] == message_id
        assert await queue.acknowledge(message_id) == 1

        dead_id = await queue.dead_letter(
            job_id="integration-job", job_type="data_quality",
            error_code="TEST_FAILURE", error_message="integration dead-letter",
        )
        dead_entries = await client.xrange(dead_stream, min="-", max="+")
        assert dead_entries[0][0] == dead_id
        assert dead_entries[0][1]["error_code"] == "TEST_FAILURE"
    finally:
        await client.delete(stream, dead_stream)
        await client.aclose()
