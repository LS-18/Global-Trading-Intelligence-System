"""
User store — persists users in TimescaleDB (users table).
Falls back to an in-memory dict when DB is unavailable (dev/testing only).

Schema additions over v1:
  • is_active      — soft-disable accounts without deleting them.
  • failed_attempts — used for persistent failed login tracking (supplement to Redis).
  • locked_until   — DB-level lockout timestamp (backup to Redis lockout).
  • last_login     — timestamp of the last successful authentication.
  • password_changed_at — enables "force re-login after password change" flows.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

import asyncpg

logger = logging.getLogger(__name__)

CREATE_USERS_TABLE = """
CREATE TABLE IF NOT EXISTS users (
    id                  SERIAL PRIMARY KEY,
    username            TEXT UNIQUE NOT NULL,
    email               TEXT UNIQUE NOT NULL,
    hashed_pw           TEXT NOT NULL,
    role                TEXT NOT NULL DEFAULT 'viewer',
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    failed_attempts     INTEGER NOT NULL DEFAULT 0,
    locked_until        TIMESTAMPTZ,
    last_login          TIMESTAMPTZ,
    password_changed_at TIMESTAMPTZ DEFAULT NOW(),
    created_at          TIMESTAMPTZ DEFAULT NOW()
);
"""

# Migration: add new columns if upgrading from v1 schema (idempotent)
MIGRATE_V2 = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                   WHERE table_name='users' AND column_name='is_active') THEN
        ALTER TABLE users ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT TRUE;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                   WHERE table_name='users' AND column_name='failed_attempts') THEN
        ALTER TABLE users ADD COLUMN failed_attempts INTEGER NOT NULL DEFAULT 0;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                   WHERE table_name='users' AND column_name='locked_until') THEN
        ALTER TABLE users ADD COLUMN locked_until TIMESTAMPTZ;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                   WHERE table_name='users' AND column_name='last_login') THEN
        ALTER TABLE users ADD COLUMN last_login TIMESTAMPTZ;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                   WHERE table_name='users' AND column_name='password_changed_at') THEN
        ALTER TABLE users ADD COLUMN password_changed_at TIMESTAMPTZ DEFAULT NOW();
    END IF;
END$$;
"""


class UserStore:
    """Thin asyncpg-based user repository."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def migrate(self) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(CREATE_USERS_TABLE)
            await conn.execute(MIGRATE_V2)
        logger.info("UserStore schema v2 ready")

    # ── Creation ─────────────────────────────────────────────────────────────

    async def create_user(
        self,
        username: str,
        email: str,
        hashed_pw: str,
        role: str = "viewer",
    ) -> dict[str, Any]:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO users (username, email, hashed_pw, role)
                VALUES ($1, $2, $3, $4)
                RETURNING id, username, email, role, is_active, created_at
                """,
                username, email, hashed_pw, role,
            )
        return dict(row)

    # ── Lookup ────────────────────────────────────────────────────────────────

    async def get_by_username(self, username: str) -> dict[str, Any] | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                """SELECT id, username, email, hashed_pw, role, is_active,
                          failed_attempts, locked_until, last_login
                   FROM users WHERE username = $1""",
                username,
            )
        return dict(row) if row else None

    async def get_by_email(self, email: str) -> dict[str, Any] | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                """SELECT id, username, email, hashed_pw, role, is_active
                   FROM users WHERE email = $1""",
                email,
            )
        return dict(row) if row else None

    async def username_exists(self, username: str) -> bool:
        return await self.get_by_username(username) is not None

    async def email_exists(self, email: str) -> bool:
        return await self.get_by_email(email) is not None

    # ── List / Admin ──────────────────────────────────────────────────────────

    async def list_users(self) -> list[dict]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                """SELECT id, username, email, role, is_active, last_login, created_at
                   FROM users ORDER BY id ASC"""
            )
        return [dict(r) for r in rows]

    async def update_role(self, username: str, role: str) -> dict | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                "UPDATE users SET role=$1 WHERE username=$2 RETURNING id, username, email, role, is_active",
                role, username,
            )
        return dict(row) if row else None

    async def delete_user(self, username: str) -> bool:
        async with self._pool.acquire() as conn:
            result = await conn.execute("DELETE FROM users WHERE username=$1", username)
        return result.split()[-1] != "0"

    # ── Account state ─────────────────────────────────────────────────────────

    async def set_active(self, username: str, active: bool) -> None:
        """Soft enable/disable a user account."""
        async with self._pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET is_active=$1 WHERE username=$2", active, username
            )

    async def update_last_login(self, username: str) -> None:
        """Stamp the last successful login time."""
        async with self._pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET last_login=NOW(), failed_attempts=0 WHERE username=$1",
                username,
            )

    async def update_password(self, username: str, hashed_pw: str) -> None:
        """Update the password hash and bump password_changed_at."""
        async with self._pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET hashed_pw=$1, password_changed_at=NOW() WHERE username=$2",
                hashed_pw, username,
            )
