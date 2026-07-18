"""
Conversation Memory
Stores per-session chat history in Redis as a capped list.
Each entry is a JSON-encoded {role, content} dict.
Sessions expire after MEMORY_TTL_SECONDS of inactivity.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)

MEMORY_TTL_SECONDS = 3600        # 1 hour idle expiry
MAX_HISTORY_TURNS = 20           # keep last 20 turns (40 messages)
REDIS_KEY_PREFIX = "agent:memory:"


class ConversationMemory:
    def __init__(self, redis: aioredis.Redis) -> None:
        self._redis = redis

    def _key(self, session_id: str) -> str:
        return f"{REDIS_KEY_PREFIX}{session_id}"

    async def get_history(self, session_id: str) -> list[dict[str, str]]:
        """Return list of {role, content} dicts, oldest first."""
        raw = await self._redis.lrange(self._key(session_id), 0, -1)
        messages = []
        for item in raw:
            try:
                messages.append(json.loads(item))
            except (json.JSONDecodeError, TypeError):
                pass
        return messages

    async def add_turn(
        self,
        session_id: str,
        user_message: str,
        assistant_message: str,
    ) -> None:
        """Append a user+assistant turn and refresh TTL."""
        key = self._key(session_id)
        pipe = self._redis.pipeline()
        pipe.rpush(key, json.dumps({"role": "user", "content": user_message}))
        pipe.rpush(key, json.dumps({"role": "assistant", "content": assistant_message}))
        # Keep only the last MAX_HISTORY_TURNS * 2 messages
        pipe.ltrim(key, -(MAX_HISTORY_TURNS * 2), -1)
        pipe.expire(key, MEMORY_TTL_SECONDS)
        await pipe.execute()

    async def clear(self, session_id: str) -> None:
        await self._redis.delete(self._key(session_id))

    async def list_sessions(self) -> list[str]:
        keys = await self._redis.keys(f"{REDIS_KEY_PREFIX}*")
        return [k.replace(REDIS_KEY_PREFIX, "") for k in keys]
