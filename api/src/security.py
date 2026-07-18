"""
security.py — Central Security Services

Provides:
  - TokenBlacklist:   Redis-backed JTI revocation (logout/logout-all).
  - AccountLockout:   Tracks failed login attempts per IP + username; locks
                      accounts after MAX_FAILURES attempts for LOCKOUT_SECONDS.
  - RefreshFamilyStore: Prevents refresh token replay via family-based rotation.
  - AuditLogger:      Structured JSON security event logger (separate log stream).

All state is stored in Redis with TTL so it self-heals on expiry.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)

# ── Audit logger (dedicated stream) ──────────────────────────────────────────

_audit = logging.getLogger("security.audit")
_audit_handler = logging.StreamHandler()
_audit_handler.setFormatter(
    logging.Formatter('%(message)s')  # raw JSON lines
)
_audit.addHandler(_audit_handler)
_audit.propagate = False
_audit.setLevel(logging.INFO)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def audit_event(event: str, **kwargs: Any) -> None:
    """Emit a structured JSON audit log line."""
    record = {"ts": _now_iso(), "event": event, **kwargs}
    _audit.info(json.dumps(record, default=str))


# ── Constants ────────────────────────────────────────────────────────────────

MAX_FAILED_ATTEMPTS  = 5      # lock after this many consecutive failures
LOCKOUT_SECONDS      = 900    # 15 minutes
FAILED_ATTEMPT_TTL   = 1800   # window to count failures (30 min)


# ── Token Blacklist ───────────────────────────────────────────────────────────

class TokenBlacklist:
    """
    Stores revoked JWT JTIs in Redis with TTL equal to the token's remaining
    validity so the key auto-expires and never accumulates stale data.

    Key format: `bl:jti:<jti>`
    """

    def __init__(self, redis_client: Any) -> None:
        self._r = redis_client  # aioredis.Redis instance

    async def revoke(self, jti: str, ttl_seconds: int, username: str = "") -> None:
        """Blacklist a JTI for ttl_seconds. Idempotent."""
        key = f"bl:jti:{jti}"
        await self._r.setex(key, ttl_seconds, username or "revoked")
        audit_event("token_revoked", jti=jti, username=username)

    async def is_revoked(self, jti: str) -> bool:
        """Return True if the JTI has been blacklisted."""
        return await self._r.exists(f"bl:jti:{jti}") > 0

    async def revoke_all_for_user(self, username: str, version_ttl: int = 604800) -> None:
        """
        Increment a per-user token version. All tokens issued before this
        increment are considered invalid.  Tokens carry a 'ver' claim;
        decode_token checks it against this counter.
        Key: `bl:ver:<username>`  TTL: 7 days (longest possible refresh life)
        """
        key = f"bl:ver:{username}"
        await self._r.incr(key)
        await self._r.expire(key, version_ttl)
        audit_event("token_revoke_all", username=username)

    async def get_user_version(self, username: str) -> int:
        """Return current token version for a user (0 if never incremented)."""
        val = await self._r.get(f"bl:ver:{username}")
        return int(val) if val else 0


# ── Account Lockout ──────────────────────────────────────────────────────────

class AccountLockout:
    """
    Tracks failed login attempts in Redis using two complementary keys:
      - `fail:ip:<ip>`       — per source IP
      - `fail:user:<name>`   — per username

    Both must be under threshold for a login attempt to proceed.
    """

    def __init__(self, redis_client: Any) -> None:
        self._r = redis_client

    def _ip_key(self, ip: str) -> str:
        return f"fail:ip:{ip}"

    def _user_key(self, username: str) -> str:
        return f"fail:user:{username}"

    def _lock_key(self, namespace: str) -> str:
        return f"lock:{namespace}"

    async def record_failure(self, ip: str, username: str) -> int:
        """Increment failure counters. Returns current IP failure count."""
        pipe = self._r.pipeline()
        for key in (self._ip_key(ip), self._user_key(username)):
            pipe.incr(key)
            pipe.expire(key, FAILED_ATTEMPT_TTL)
        results = await pipe.execute()
        ip_count: int = results[0]

        # Lock if threshold crossed
        if ip_count >= MAX_FAILED_ATTEMPTS:
            await self._r.setex(self._lock_key(self._ip_key(ip)), LOCKOUT_SECONDS, "1")
            audit_event("account_locked", reason="ip_threshold", ip=ip, username=username, count=ip_count)

        user_count_result = await self._r.get(self._user_key(username))
        user_count = int(user_count_result) if user_count_result else 0
        if user_count >= MAX_FAILED_ATTEMPTS:
            await self._r.setex(self._lock_key(self._user_key(username)), LOCKOUT_SECONDS, "1")
            audit_event("account_locked", reason="user_threshold", ip=ip, username=username, count=user_count)

        audit_event("login_failed", ip=ip, username=username, ip_count=ip_count, user_count=user_count)
        return ip_count

    async def is_locked(self, ip: str, username: str) -> tuple[bool, str]:
        """Return (is_locked, reason). Checks both IP and username locks."""
        pipe = self._r.pipeline()
        pipe.exists(self._lock_key(self._ip_key(ip)))
        pipe.exists(self._lock_key(self._user_key(username)))
        results = await pipe.execute()
        if results[0]:
            return True, f"Too many failed attempts from your IP. Try again in {LOCKOUT_SECONDS // 60} minutes."
        if results[1]:
            return True, f"Account temporarily locked due to repeated failures. Try again in {LOCKOUT_SECONDS // 60} minutes."
        return False, ""

    async def clear(self, ip: str, username: str) -> None:
        """Reset failure counters on successful login."""
        pipe = self._r.pipeline()
        for key in (
            self._ip_key(ip), self._user_key(username),
            self._lock_key(self._ip_key(ip)),
            self._lock_key(self._user_key(username)),
        ):
            pipe.delete(key)
        await pipe.execute()
        audit_event("login_success", ip=ip, username=username)


# ── Refresh Token Family Store ────────────────────────────────────────────────

class RefreshFamilyStore:
    """
    Implements refresh token rotation with family tracking.

    On each refresh:
      1. Check that the presented JTI is in the valid set for the family.
      2. Revoke the old JTI.
      3. Issue a new JTI and store it in the family.

    If an already-revoked JTI is presented (replay attack), the entire
    family is invalidated (revoke-all for the user).

    Key: `rtf:<family_id>`  →  hash of {jti: issued_at}
    """

    FAMILY_TTL = 7 * 24 * 3600  # 7 days

    def __init__(self, redis_client: Any) -> None:
        self._r = redis_client

    async def create_family(self, family_id: str, jti: str) -> None:
        """Register a new refresh token family with the initial JTI."""
        key = f"rtf:{family_id}"
        await self._r.hset(key, jti, _now_iso())
        await self._r.expire(key, self.FAMILY_TTL)

    async def rotate(self, family_id: str, old_jti: str, new_jti: str) -> bool:
        """
        Rotate: invalidate old_jti, add new_jti.
        Returns False if old_jti is not in the family (replay detected).
        """
        key = f"rtf:{family_id}"
        existing = await self._r.hexists(key, old_jti)
        if not existing:
            # Possible replay — nuke the family
            await self._r.delete(key)
            audit_event("refresh_token_replay_detected", family_id=family_id, old_jti=old_jti)
            return False
        pipe = self._r.pipeline()
        pipe.hdel(key, old_jti)
        pipe.hset(key, new_jti, _now_iso())
        pipe.expire(key, self.FAMILY_TTL)
        await pipe.execute()
        return True

    async def invalidate_family(self, family_id: str) -> None:
        """Revoke the entire family (logout-all)."""
        await self._r.delete(f"rtf:{family_id}")


def generate_jti() -> str:
    """Generate a cryptographically random JWT ID."""
    return str(uuid.uuid4())
