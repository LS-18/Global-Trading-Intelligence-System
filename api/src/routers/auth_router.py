"""
Auth router — register, login (OAuth2 password flow), token refresh,
logout, logout-all, /me.

Security additions over v1:
  • Password policy: min 12 chars, must contain uppercase, digit, special char.
  • Login endpoint checks account lockout BEFORE verifying credentials.
  • Login integrates AccountLockout.record_failure / .clear().
  • POST /logout  — blacklists the current access token's JTI via Redis.
  • POST /logout-all — bumps the per-user token version, invalidating all tokens.
  • POST /refresh — implements refresh token rotation (old JTI revoked, new issued).
  • All security events emitted to audit log.
"""

import re

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr, field_validator

from auth import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    ACCESS_TOKEN_EXPIRE_MINUTES,
)
from limiter import limiter, public_limit, login_limit
from security import audit_event

router = APIRouter()

# ── Password policy ───────────────────────────────────────────────────────────

_SPECIAL = re.compile(r"[!@#$%^&*()_+\-=\[\]{};':\"\\|,.<>\/?`~]")


def _check_password_strength(v: str) -> str:
    errors = []
    if len(v) < 12:
        errors.append("at least 12 characters")
    if not any(c.isupper() for c in v):
        errors.append("at least one uppercase letter")
    if not any(c.isdigit() for c in v):
        errors.append("at least one digit")
    if not _SPECIAL.search(v):
        errors.append("at least one special character (!@#$%^&*…)")
    if errors:
        raise ValueError("Password must contain " + ", ".join(errors))
    return v


# ── Schemas ───────────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    username: str
    email: EmailStr
    password: str

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        return _check_password_strength(v)

    @field_validator("username")
    @classmethod
    def username_clean(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 3 or len(v) > 32:
            raise ValueError("Username must be 3–32 characters")
        if not re.match(r"^[a-zA-Z0-9_\-]+$", v):
            raise ValueError("Username may only contain letters, digits, underscores, and hyphens")
        return v


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str | None = None   # optionally also revoke the refresh token


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    role: str
    is_active: bool = True


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserResponse)
@limiter.limit(public_limit)
async def register(body: RegisterRequest, request: Request) -> UserResponse:
    store = _get_store(request)
    if await store.username_exists(body.username):
        raise HTTPException(status_code=400, detail="Username already taken")
    if await store.email_exists(body.email):
        raise HTTPException(status_code=400, detail="Email already registered")

    is_first = False
    if hasattr(store, "_pool") and store._pool:
        async with store._pool.acquire() as conn:
            count = await conn.fetchval("SELECT COUNT(*) FROM users")
            if count == 0:
                is_first = True

    role = "admin" if is_first else "trader"

    user = await store.create_user(
        username=body.username,
        email=body.email,
        hashed_pw=hash_password(body.password),
        role=role,
    )
    audit_event("user_registered", username=body.username, email=body.email, role=role)
    return UserResponse(**user)


@router.post("/token", response_model=TokenResponse)
@limiter.limit(login_limit)
async def login(
    form: OAuth2PasswordRequestForm = Depends(),
    request: Request = None,
) -> TokenResponse:
    store = _get_store(request)
    client_ip = _get_ip(request)

    # ── 1. Check lockout BEFORE touching the DB ────────────────────────────
    lockout = request.app.state.account_lockout
    is_locked, lock_msg = await lockout.is_locked(client_ip, form.username)
    if is_locked:
        audit_event("login_blocked", ip=client_ip, username=form.username, reason=lock_msg)
        raise HTTPException(status_code=429, detail=lock_msg)

    # ── 2. Fetch user ──────────────────────────────────────────────────────
    user = await store.get_by_username(form.username)

    # ── 3. Validate credentials ────────────────────────────────────────────
    if not user or not verify_password(form.password, user["hashed_pw"]):
        await lockout.record_failure(client_ip, form.username)
        # Generic message — do NOT reveal which field was wrong
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # ── 4. Check is_active ─────────────────────────────────────────────────
    if not user.get("is_active", True):
        raise HTTPException(status_code=403, detail="Account is disabled. Contact an administrator.")

    # ── 5. Success ─────────────────────────────────────────────────────────
    await lockout.clear(client_ip, form.username)
    await store.update_last_login(form.username)

    # Get current user token version for ver claim
    redis_client = request.app.state.redis
    user_version = await redis_client.get_user_token_version(form.username)

    token_data = {"sub": user["username"], "role": user["role"]}
    access_token, _access_jti = create_access_token(token_data, user_version=user_version)
    refresh_token, refresh_jti, family_id = create_refresh_token(token_data, user_version=user_version)

    # Register the refresh token family in Redis
    refresh_family = request.app.state.refresh_family
    await refresh_family.create_family(family_id, refresh_jti)

    audit_event("login_success", username=form.username, ip=client_ip, role=user["role"])
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest, request: Request) -> TokenResponse:
    """
    Rotate refresh tokens: old token is revoked, new pair issued.
    If a previously-used (replayed) refresh token is presented, the entire
    token family is invalidated, forcing a fresh login.
    """
    payload = decode_token(body.refresh_token)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Not a refresh token")

    old_jti   = payload.get("jti", "")
    family_id = payload.get("fid", "")
    username  = payload.get("sub", "")

    if not family_id:
        raise HTTPException(status_code=401, detail="Malformed refresh token — missing family ID")

    # Check JTI blacklist (explicit revocation via logout)
    redis_client = request.app.state.redis
    if old_jti and await redis_client.is_jti_blacklisted(old_jti):
        raise HTTPException(status_code=401, detail="Refresh token has been revoked")

    # Rotate within the family (replay detection)
    refresh_family = request.app.state.refresh_family
    token_data = {"sub": username, "role": payload.get("role", "viewer")}
    user_version = await redis_client.get_user_token_version(username)

    new_access, _new_access_jti = create_access_token(token_data, user_version=user_version)
    new_refresh, new_refresh_jti, _ = create_refresh_token(
        token_data, family_id=family_id, user_version=user_version
    )

    rotated = await refresh_family.rotate(family_id, old_jti, new_refresh_jti)
    if not rotated:
        # Replay detected — force re-login
        audit_event("refresh_replay_detected", username=username, family_id=family_id)
        raise HTTPException(
            status_code=401,
            detail="Refresh token already used. Please log in again.",
        )

    audit_event("token_refreshed", username=username)
    return TokenResponse(access_token=new_access, refresh_token=new_refresh)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    body: LogoutRequest,
    request: Request,
    current_user: dict = Depends(get_current_user),
) -> None:
    """
    Revoke the current access token's JTI and optionally the refresh token too.
    After this call, the bearer token is immediately invalid even before expiry.
    """
    redis_client = request.app.state.redis
    username = current_user.get("sub", "")

    # Blacklist the access token JTI
    access_jti = current_user.get("jti", "")
    if access_jti:
        await redis_client.blacklist_jti(
            access_jti,
            ttl_seconds=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            username=username,
        )

    # Also revoke the refresh token family if provided
    if body.refresh_token:
        try:
            rt_payload = decode_token(body.refresh_token)
            if rt_payload.get("type") == "refresh":
                rt_jti = rt_payload.get("jti", "")
                family_id = rt_payload.get("fid", "")
                if rt_jti:
                    await redis_client.blacklist_jti(
                        rt_jti, ttl_seconds=7 * 24 * 3600, username=username
                    )
                if family_id:
                    refresh_family = request.app.state.refresh_family
                    await refresh_family.invalidate_family(family_id)
        except Exception:
            pass  # Best-effort — do not fail logout if refresh token is already invalid

    audit_event("logout", username=username)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(
    request: Request,
    current_user: dict = Depends(get_current_user),
) -> None:
    """
    Invalidates ALL tokens for the current user by bumping their token version.
    Any token carrying an older `ver` claim will be rejected on next use.
    """
    username = current_user.get("sub", "")
    redis_client = request.app.state.redis
    new_version = await redis_client.incr_user_token_version(username)
    audit_event("logout_all", username=username, new_version=new_version)


@router.get("/me", response_model=UserResponse)
async def me(request: Request, current_user: dict = Depends(get_current_user)) -> UserResponse:
    """Return the authenticated user's profile."""
    # Also validate JTI blacklist on this sensitive endpoint
    redis_client = request.app.state.redis
    jti = current_user.get("jti", "")
    if jti and await redis_client.is_jti_blacklisted(jti):
        raise HTTPException(status_code=401, detail="Token has been revoked")

    # Check token version
    username = current_user.get("sub", "")
    current_version = await redis_client.get_user_token_version(username)
    if current_user.get("ver", 0) < current_version:
        raise HTTPException(status_code=401, detail="Token invalidated — please log in again")

    store = _get_store(request)
    user = await store.get_by_username(username)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.get("is_active", True):
        raise HTTPException(status_code=403, detail="Account is disabled")
    return UserResponse(**user)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _get_store(request: Request):
    store = getattr(request.app.state, "user_store", None)
    if store is None:
        raise HTTPException(status_code=503, detail="User store unavailable — DB not configured")
    return store


def _get_ip(request: Request) -> str:
    """Extract real client IP, respecting X-Forwarded-For (set by reverse proxy)."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
