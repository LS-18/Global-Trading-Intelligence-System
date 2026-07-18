"""
Redis Publisher
Serialises events to JSON and appends them to Redis streams (XADD).
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)

STREAM_MAX_LEN = 100_000  # cap each stream at ~100k entries


class RedisPublisher:
    def __init__(self, host: str = "redis", port: int = 6379) -> None:
        self._host = host
        self._port = port
        self._password = os.getenv("REDIS_PASSWORD") or None
        self._redis: aioredis.Redis | None = None

    async def connect(self) -> None:
        self._redis = aioredis.Redis(
            host=self._host,
            port=self._port,
            password=self._password,
            decode_responses=True,
        )
        await self._redis.ping()
        logger.info("Connected to Redis at %s:%d", self._host, self._port)

    async def publish(self, stream: str, data: dict[str, Any]) -> None:
        if self._redis is None:
            raise RuntimeError("RedisPublisher not connected")
        payload = {k: json.dumps(v) if not isinstance(v, str) else v for k, v in data.items()}
        await self._redis.xadd(stream, payload, maxlen=STREAM_MAX_LEN, approximate=True)

    async def close(self) -> None:
        if self._redis:
            await self._redis.aclose()
            logger.info("Redis connection closed")
