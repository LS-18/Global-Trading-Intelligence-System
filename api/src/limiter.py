"""
Rate limiter setup using slowapi (Starlette-compatible wrapper around limits).

Limits applied (tightened from v1):
  - login_limit:      5  requests / minute per IP  (brute-force protection)
  - public_limit:     10 requests / minute per IP  (registration, health)
  - protected_limit:  60 requests / minute per user
  - heavy_limit:      10 requests / minute per user (LLM / agent calls)
  - admin_limit:      30 requests / minute per user (admin operations)
  - ws_limit:         exempt (long-lived connections)

Key function:
  Uses the JWT `sub` claim when available, falls back to remote IP.
  This means a logged-in user's limit travels with their identity even
  behind a load balancer or NAT where multiple users share an IP.
"""

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address


def _get_user_or_ip(request: Request) -> str:
    """
    Use JWT sub claim when available, fall back to remote IP.
    The token is decoded here instead of relying on FastAPI dependency
    injection because slowapi key functions run before route dependencies.
    """
    # 1. Check if upstream middleware already stashed the user
    user = getattr(request.state, "current_user", None)
    if user and isinstance(user, dict) and "sub" in user:
        return f"user:{user['sub']}"

    # 2. Try to extract from the Authorization header directly
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        try:
            token = auth_header.split(" ", 1)[1]
            from auth import decode_token
            payload = decode_token(token)
            if payload.get("type") == "access" and "sub" in payload:
                return f"user:{payload['sub']}"
        except Exception:
            pass  # Fall through to IP-based limiting

    # 3. Fall back to remote IP
    return get_remote_address(request)


# ── Limiter instance ──────────────────────────────────────────────────────────

limiter = Limiter(
    key_func=_get_user_or_ip,
    default_limits=["120/minute"],   # global safety net
)

# ── Named limit strings (import these in routers) ─────────────────────────────

login_limit     = "5/minute"    # POST /auth/token  — strict brute-force guard
public_limit    = "10/minute"   # POST /auth/register, GET /health
protected_limit = "60/minute"   # standard protected routes
heavy_limit     = "10/minute"   # agent LLM calls (expensive)
admin_limit     = "30/minute"   # admin routes
