"""Redis client for the agent service."""

from __future__ import annotations

import logging
import os
from typing import Any

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)

SYMBOLS = os.getenv("SYMBOLS", "BTCUSDT,ETHUSDT,SOLUSDT").split(",")


class RedisClient:
    def __init__(self, host: str = "redis", port: int = 6379) -> None:
        self._host = host
        self._port = port
        self._password = os.getenv("REDIS_PASSWORD") or None
        self.redis: aioredis.Redis | None = None

    async def connect(self) -> None:
        self.redis = aioredis.Redis(
            host=self._host,
            port=self._port,
            password=self._password,
            decode_responses=True,
        )
        await self.redis.ping()
        logger.info("Agent RedisClient connected")

    async def close(self) -> None:
        if self.redis:
            await self.redis.aclose()

    async def get_all_signals(self) -> list[dict[str, Any]]:
        assert self.redis
        results = []
        for sym in SYMBOLS:
            data = await self.redis.hgetall(f"signals:{sym}")
            if data:
                results.append(data)
        return results
