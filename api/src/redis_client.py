"""
Redis client singleton for the API service.

Enhancements over v1:
  • Supports REDIS_PASSWORD env var — connects with AUTH if set.
  • Exposes JTI blacklist helpers used by the logout flow.
  • Exposes failed-login counter helpers used by AccountLockout.
  • Exposes per-user token version helpers for logout-all.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)


class RedisClient:
    def __init__(
        self,
        host: str = "redis",
        port: int = 6379,
        password: str | None = None,
    ) -> None:
        self._host = host
        self._port = port
        self._password = password or os.getenv("REDIS_PASSWORD") or None
        self.redis: aioredis.Redis | None = None

    async def connect(self) -> None:
        self.redis = aioredis.Redis(
            host=self._host,
            port=self._port,
            password=self._password,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
            retry_on_timeout=True,
        )
        await self.redis.ping()
        logger.info(
            "API RedisClient connected to %s:%d (auth=%s)",
            self._host, self._port,
            "enabled" if self._password else "disabled",
        )

    async def close(self) -> None:
        if self.redis:
            await self.redis.aclose()

    # ── Market data helpers ──────────────────────────────────────────────────

    async def get_hash(self, key: str) -> dict[str, str]:
        assert self.redis
        return await self.redis.hgetall(key)

    async def get_all_signals(self, symbols: list[str]) -> list[dict[str, Any]]:
        results = []
        for sym in symbols:
            data = await self.get_hash(f"signals:{sym}")
            if data:
                results.append(data)
        return results

    async def xread_latest(self, stream: str, count: int = 50) -> list[dict]:
        assert self.redis
        resp = await self.redis.xrevrange(stream, count=count)
        out = []
        for _msg_id, fields in resp:
            parsed = {}
            for k, v in fields.items():
                try:
                    parsed[k] = json.loads(v)
                except (json.JSONDecodeError, TypeError):
                    parsed[k] = v
            out.append(parsed)
        return out

    # ── JTI Blacklist ────────────────────────────────────────────────────────

    async def blacklist_jti(self, jti: str, ttl_seconds: int, username: str = "") -> None:
        """Revoke a JTI for ttl_seconds (auto-expires, no cleanup needed)."""
        assert self.redis
        await self.redis.setex(f"bl:jti:{jti}", ttl_seconds, username or "revoked")

    async def is_jti_blacklisted(self, jti: str) -> bool:
        """True if the JTI has been revoked."""
        assert self.redis
        return await self.redis.exists(f"bl:jti:{jti}") > 0

    # ── Per-user token version (for logout-all) ──────────────────────────────

    async def incr_user_token_version(self, username: str) -> int:
        """Bump the user's token version. All tokens with an older 'ver' claim
        are treated as invalid. Returns the new version number."""
        assert self.redis
        key = f"bl:ver:{username}"
        version = await self.redis.incr(key)
        await self.redis.expire(key, 7 * 24 * 3600)  # 7 days max refresh life
        return version

    async def get_user_token_version(self, username: str) -> int:
        """Return current token version (0 = never bumped)."""
        assert self.redis
        val = await self.redis.get(f"bl:ver:{username}")
        return int(val) if val else 0

    # ── Failed-login tracking ────────────────────────────────────────────────

    async def incr_failed_login(self, key: str, ttl: int = 1800) -> int:
        """Increment a failure counter and (re-)set its TTL. Returns new count."""
        assert self.redis
        count = await self.redis.incr(key)
        await self.redis.expire(key, ttl)
        return count

    async def get_failed_login(self, key: str) -> int:
        """Return current failure count (0 if key missing)."""
        assert self.redis
        val = await self.redis.get(key)
        return int(val) if val else 0

    async def clear_failed_login(self, *keys: str) -> None:
        """Delete one or more failure/lock counter keys."""
        assert self.redis
        if keys:
            await self.redis.delete(*keys)

    async def set_lock(self, key: str, ttl: int) -> None:
        """Set an arbitrary lock key that expires automatically."""
        assert self.redis
        await self.redis.setex(key, ttl, "1")

    async def is_locked(self, key: str) -> bool:
        """True if the lock key exists."""
        assert self.redis
        return await self.redis.exists(key) > 0

    # ── Refresh token family ─────────────────────────────────────────────────

    async def set_refresh_family(self, family_id: str, jti: str, ttl: int = 604800) -> None:
        """Store a new refresh token JTI in a family hash."""
        assert self.redis
        await self.redis.hset(f"rtf:{family_id}", jti, "1")
        await self.redis.expire(f"rtf:{family_id}", ttl)

    async def rotate_refresh_family(
        self, family_id: str, old_jti: str, new_jti: str, ttl: int = 604800
    ) -> bool:
        """
        Atomically swap old_jti for new_jti in the family.
        Returns False (replay detected) if old_jti not found → entire family deleted.
        """
        assert self.redis
        key = f"rtf:{family_id}"
        exists = await self.redis.hexists(key, old_jti)
        if not exists:
            await self.redis.delete(key)
            return False
        pipe = self.redis.pipeline()
        pipe.hdel(key, old_jti)
        pipe.hset(key, new_jti, "1")
        pipe.expire(key, ttl)
        await pipe.execute()
        return True

    async def delete_refresh_family(self, family_id: str) -> None:
        """Invalidate an entire refresh token family (logout-all)."""
        assert self.redis
        await self.redis.delete(f"rtf:{family_id}")
