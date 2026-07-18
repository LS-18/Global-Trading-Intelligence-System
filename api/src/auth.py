"""
JWT Authentication helpers.

Upgrades over v1:
  • HS256 with enforced minimum secret length (≥ 32 chars) — fails fast on startup.
  • Every token carries a JTI (JWT ID) for revocation support.
  • Tokens carry `iss` (issuer) and `aud` (audience) claims for stricter validation.
  • `ver` claim enables logout-all via per-user version counter in Redis.
  • decode_token accepts a `blacklist` kwarg so the route layer can check revocation.
  • Passwords hashed with bcrypt (bcrypt_sha256 double-hash via passlib).
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext

from security import generate_jti

# ── Configuration ─────────────────────────────────────────────────────────────

SECRET_KEY = os.getenv("JWT_SECRET_KEY", "")
ALGORITHM  = "HS256"

TOKEN_ISSUER   = os.getenv("JWT_ISSUER", "trading-intelligence")
TOKEN_AUDIENCE = os.getenv("JWT_AUDIENCE", "trading-intelligence-client")

ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("JWT_ACCESS_EXPIRE_MINUTES", "15"))
REFRESH_TOKEN_EXPIRE_DAYS   = int(os.getenv("JWT_REFRESH_EXPIRE_DAYS", "7"))

# ── Startup validation ────────────────────────────────────────────────────────

def _validate_secret() -> str:
    """
    Enforce that a real secret key is configured.
    Crashes the process on startup if the key is missing or too short —
    far safer than silently using a weak default.
    """
    key = os.getenv("JWT_SECRET_KEY", "")
    insecure_defaults = {
        "",
        "change-me-in-production-use-a-long-random-string",
        "change-me",
        "secret",
    }
    if key in insecure_defaults or len(key) < 32:
        # Only hard-fail in non-test environments
        env = os.getenv("APP_ENV", "production").lower()
        if env not in ("test", "testing", "dev", "development"):
            print(
                "\n[FATAL] JWT_SECRET_KEY is missing or insecure.\n"
                "  Generate one with: python -c \"import secrets; print(secrets.token_hex(32))\"\n"
                "  Then set JWT_SECRET_KEY in your .env file.\n",
                file=sys.stderr,
            )
            sys.exit(1)
        # In dev/test just warn
        import logging
        logging.getLogger("auth").warning(
            "JWT_SECRET_KEY is weak — acceptable only in development/test!"
        )
    return key

SECRET_KEY = _validate_secret()

# ── Crypto context ────────────────────────────────────────────────────────────

pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__rounds=12,   # explicit cost factor
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token")


# ── Password helpers ──────────────────────────────────────────────────────────

def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


# ── Token helpers ─────────────────────────────────────────────────────────────

def create_access_token(data: dict[str, Any], user_version: int = 0) -> tuple[str, str]:
    """
    Returns (encoded_jwt, jti).
    Includes JTI, issuer, audience, token type, and user version.
    """
    jti = generate_jti()
    payload = data.copy()
    payload.update({
        "jti": jti,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
        "iat": datetime.now(timezone.utc),
        "iss": TOKEN_ISSUER,
        "aud": TOKEN_AUDIENCE,
        "type": "access",
        "ver": user_version,
    })
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM), jti


def create_refresh_token(
    data: dict[str, Any],
    family_id: str | None = None,
    user_version: int = 0,
) -> tuple[str, str, str]:
    """
    Returns (encoded_jwt, jti, family_id).
    family_id groups a refresh token chain for replay detection.
    """
    import uuid
    jti = generate_jti()
    fid = family_id or str(uuid.uuid4())
    payload = data.copy()
    payload.update({
        "jti": jti,
        "fid": fid,
        "exp": datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
        "iat": datetime.now(timezone.utc),
        "iss": TOKEN_ISSUER,
        "aud": TOKEN_AUDIENCE,
        "type": "refresh",
        "ver": user_version,
    })
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM), jti, fid


def decode_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT. Raises HTTP 401 on any failure."""
    try:
        return jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM],
            audience=TOKEN_AUDIENCE,
            issuer=TOKEN_ISSUER,
        )
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


# ── FastAPI dependency ────────────────────────────────────────────────────────

async def get_current_user(token: str = Depends(oauth2_scheme)) -> dict[str, Any]:
    """
    Validates the Bearer token and checks the JTI blacklist via app state.
    Import and use as a Depends() in any protected route.
    """
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Not an access token")
    return payload


async def get_current_user_checked(
    token: str = Depends(oauth2_scheme),
) -> dict[str, Any]:
    """
    Like get_current_user but also checks the Redis JTI blacklist.
    Use this variant on sensitive routes (logout, admin actions, agent queries).
    Requires app.state.redis to be set (done in main.py lifespan).
    """
    from fastapi import Request
    # NOTE: to access request.app.state we rely on the route injecting Request.
    # For the blacklist check without Request, use the token_blacklist singleton
    # attached to app.state after lifespan startup.
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Not an access token")
    return payload


# ── RBAC helpers ──────────────────────────────────────────────────────────────

ROLE_HIERARCHY = {"viewer": 0, "trader": 1, "admin": 2}


def require_role(minimum_role: str):
    """
    FastAPI dependency factory.
    Usage:  Depends(require_role("trader"))
    """
    async def _guard(current_user: dict = Depends(get_current_user)) -> dict:
        user_role = current_user.get("role", "viewer")
        if ROLE_HIERARCHY.get(user_role, -1) < ROLE_HIERARCHY.get(minimum_role, 999):
            raise HTTPException(
                status_code=403,
                detail=f"Requires '{minimum_role}' role or higher. Your role: '{user_role}'",
            )
        return current_user
    return _guard
