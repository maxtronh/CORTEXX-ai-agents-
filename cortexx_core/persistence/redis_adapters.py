from __future__ import annotations

import os
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import ResponseError


def create_redis_client() -> Redis:
    return Redis.from_url(
        os.getenv("REDIS_URL", "redis://localhost:6379/0"),
        decode_responses=True, socket_connect_timeout=2, socket_timeout=10,
        health_check_interval=30,
    )


class CacheAdapter:
    def __init__(self, client: Redis, *, prefix: str = "cortexx:cache:"):
        self.client, self.prefix = client, prefix

    async def get(self, key: str) -> str | None:
        return await self.client.get(f"{self.prefix}{key}")

    async def set(self, key: str, value: str, *, ttl_seconds: int = 300) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        await self.client.set(f"{self.prefix}{key}", value, ex=ttl_seconds)


class QueueAdapter:
    """Redis Streams are dispatch hints; PostgreSQL remains the durable job ledger."""

    def __init__(
        self,
        client: Redis,
        *,
        stream: str = "cortexx:jobs",
        dead_letter_stream: str = "cortexx:jobs:dead",
        group: str = "cortexx-workers",
    ):
        self.client = client
        self.stream = stream
        self.dead_letter_stream = dead_letter_stream
        self.group = group

    async def enqueue(self, *, job_id: str, job_type: str) -> str:
        return await self.client.xadd(
            self.stream,
            {"job_id": job_id, "job_type": job_type},
            maxlen=10_000,
            approximate=True,
        )

    async def ensure_group(self) -> None:
        try:
            await self.client.xgroup_create(
                self.stream, self.group, id="0-0", mkstream=True,
            )
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def read_new(
        self, *, consumer: str, count: int = 10, block_ms: int = 5_000,
    ) -> list[tuple[str, dict[str, str]]]:
        batches = await self.client.xreadgroup(
            self.group, consumer, {self.stream: ">"}, count=count, block=block_ms,
        )
        if not batches:
            return []
        return [message for _, messages in batches for message in messages]

    async def claim_pending(
        self, *, consumer: str, min_idle_ms: int = 30_000, count: int = 10,
    ) -> list[tuple[str, dict[str, str]]]:
        response = await self.client.xautoclaim(
            self.stream, self.group, consumer,
            min_idle_time=min_idle_ms, start_id="0-0", count=count,
        )
        return response[1]

    async def acknowledge(self, message_id: str) -> int:
        return int(await self.client.xack(self.stream, self.group, message_id))

    async def dead_letter(
        self, *, job_id: str, job_type: str, error_code: str, error_message: str,
    ) -> str:
        return await self.client.xadd(
            self.dead_letter_stream,
            {
                "job_id": job_id,
                "job_type": job_type,
                "error_code": error_code[:100],
                "error_message": error_message[:4000],
            },
            maxlen=10_000,
            approximate=True,
        )

    async def ping(self) -> bool:
        return bool(await self.client.ping())
