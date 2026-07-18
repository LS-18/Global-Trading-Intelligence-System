"""
Redis Store — processing service abstraction over Redis streams and hashes.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)


class RedisStore:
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
        logger.info("RedisStore connected to %s:%d", self._host, self._port)

    async def close(self) -> None:
        if self._redis:
            await self._redis.aclose()

    async def create_group(self, stream: str, group: str) -> None:
        assert self._redis
        await self._redis.xgroup_create(stream, group, id="0", mkstream=True)

    async def read_stream(
        self,
        stream: str,
        group: str,
        consumer: str,
        block_ms: int = 1000,
        count: int = 100,
    ) -> list[tuple[str, dict]]:
        assert self._redis
        resp = await self._redis.xreadgroup(
            groupname=group,
            consumername=consumer,
            streams={stream: ">"},
            count=count,
            block=block_ms,
        )
        if not resp:
            return []
        results = []
        for _stream, messages in resp:
            for msg_id, fields in messages:
                results.append((msg_id, fields))
        return results

    async def ack(self, stream: str, group: str, msg_id: str) -> None:
        assert self._redis
        await self._redis.xack(stream, group, msg_id)

    async def set_hash(self, key: str, data: dict[str, str]) -> None:
        assert self._redis
        await self._redis.hset(key, mapping=data)

    async def xadd(self, stream: str, data: dict[str, Any], maxlen: int = 50_000) -> None:
        assert self._redis
        payload = {k: json.dumps(v) if not isinstance(v, str) else v for k, v in data.items()}
        await self._redis.xadd(stream, payload, maxlen=maxlen, approximate=True)
