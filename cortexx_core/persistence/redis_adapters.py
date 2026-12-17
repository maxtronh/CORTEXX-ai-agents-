from __future__ import annotations

import os
from redis.asyncio import Redis


def create_redis_client() -> Redis:
    return Redis.from_url(
        os.getenv("REDIS_URL", "redis://localhost:6379/0"),
        decode_responses=True, socket_connect_timeout=2, socket_timeout=2,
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
    """Redis Streams are ephemeral coordination; PostgreSQL remains the durable job ledger."""

    def __init__(self, client: Redis, *, stream: str = "cortexx:jobs"):
        self.client, self.stream = client, stream

    async def enqueue(self, *, job_id: str, job_type: str) -> str:
        return await self.client.xadd(self.stream, {"job_id": job_id, "job_type": job_type})

    async def ping(self) -> bool:
        return bool(await self.client.ping())
