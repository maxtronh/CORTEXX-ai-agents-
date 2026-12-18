from redis.exceptions import ResponseError

from cortexx_core.persistence.redis_adapters import QueueAdapter


class FakeStreamClient:
    def __init__(self):
        self.entries = []
        self.group_calls = []
        self.acked = []
        self.claim_start_ids = []

    async def xadd(self, stream, fields, maxlen=None, approximate=True):
        self.entries.append((stream, fields, maxlen, approximate))
        return f"0-{len(self.entries)}"

    async def xgroup_create(self, stream, group, id, mkstream):
        self.group_calls.append((stream, group, id, mkstream))
        raise ResponseError("BUSYGROUP Consumer Group name already exists")

    async def xreadgroup(self, group, consumer, streams, count, block):
        return [(next(iter(streams)), [("0-1", {"job_id": "job-1", "job_type": "data_quality"})])]

    async def xautoclaim(self, stream, group, consumer, min_idle_time, start_id, count):
        self.claim_start_ids.append(start_id)
        return ("0-2", [("0-1", {"job_id": "job-1"})], [])

    async def xack(self, stream, group, message_id):
        self.acked.append((stream, group, message_id))
        return 1


import pytest


@pytest.mark.asyncio
async def test_redis_stream_group_publish_read_reclaim_ack_and_dead_letter():
    client = FakeStreamClient()
    queue = QueueAdapter(client)
    await queue.ensure_group()
    assert client.group_calls == [("cortexx:jobs", "cortexx-workers", "0-0", True)]

    message_id = await queue.enqueue(job_id="job-1", job_type="data_quality")
    assert message_id == "0-1"
    assert client.entries[-1][2] is None

    fresh = await queue.read_new(consumer="worker-a")
    assert fresh[0][1]["job_id"] == "job-1"
    pending = await queue.claim_pending(consumer="worker-b")
    assert pending[0][0] == "0-1"
    await queue.claim_pending(consumer="worker-b")
    assert client.claim_start_ids == ["0-0", "0-2"]
    assert await queue.acknowledge("0-1") == 1

    dead_id = await queue.dead_letter(
        job_id="job-1", job_type="data_quality",
        error_code="FAILED", error_message="terminal failure",
    )
    assert dead_id == "0-2"
    assert client.entries[-1][0] == "cortexx:jobs:dead"
    assert client.entries[-1][2] is None
