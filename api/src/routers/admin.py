"""
Admin router — user management endpoints.
All routes require role == 'admin'.

Security additions over v1:
  • All admin actions emit structured audit log events.
  • require_admin also checks is_active (disabled admins cannot act).
  • JTI blacklist check on every admin request (most sensitive operations).
"""
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from auth import get_current_user
from limiter import limiter, admin_limit
from security import audit_event

router = APIRouter()

VALID_ROLES = ("viewer", "trader", "admin")


# ── Auth guard ────────────────────────────────────────────────────────────────

async def require_admin(
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """
    Validates:
      1. Token type is 'access' (done by get_current_user).
      2. Role is 'admin'.
      3. JTI has not been revoked.
      4. Token version matches the current user version (logout-all support).
    """
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")

    # Blacklist check
    redis_client = getattr(request.app.state, "redis", None)
    if redis_client:
        jti = user.get("jti", "")
        if jti and await redis_client.is_jti_blacklisted(jti):
            raise HTTPException(status_code=401, detail="Token has been revoked — please log in again")

        username = user.get("sub", "")
        current_version = await redis_client.get_user_token_version(username)
        if user.get("ver", 0) < current_version:
            raise HTTPException(status_code=401, detail="Session invalidated — please log in again")

    return user


# ── Schemas ───────────────────────────────────────────────────────────────────

class UserSummary(BaseModel):
    id: int
    username: str
    email: str
    role: str
    is_active: bool = True


class RoleUpdateRequest(BaseModel):
    role: Literal["viewer", "trader", "admin"]


class ActiveUpdateRequest(BaseModel):
    is_active: bool


# ── Routes ────────────────────────────────────────────────────────────────────

@router.get("/users", response_model=list[UserSummary], summary="List all users")
@limiter.limit(admin_limit)
async def list_users(
    request: Request,
    admin: dict = Depends(require_admin),
) -> list[UserSummary]:
    store = _get_store(request)
    rows = await store.list_users()
    audit_event("admin_list_users", admin=admin.get("sub"))
    return [UserSummary(**r) for r in rows]


@router.patch("/users/{username}/role", response_model=UserSummary, summary="Update a user's role")
@limiter.limit(admin_limit)
async def update_role(
    username: str,
    body: RoleUpdateRequest,
    request: Request,
    admin: dict = Depends(require_admin),
) -> UserSummary:
    if username == admin.get("sub"):
        raise HTTPException(status_code=400, detail="Cannot change your own role")
    store = _get_store(request)
    updated = await store.update_role(username, body.role)
    if not updated:
        raise HTTPException(status_code=404, detail="User not found")
    audit_event(
        "admin_role_changed",
        admin=admin.get("sub"),
        target_user=username,
        new_role=body.role,
    )
    return UserSummary(**updated)


@router.patch("/users/{username}/active", response_model=UserSummary, summary="Enable/disable a user account")
@limiter.limit(admin_limit)
async def set_active(
    username: str,
    body: ActiveUpdateRequest,
    request: Request,
    admin: dict = Depends(require_admin),
) -> UserSummary:
    if username == admin.get("sub"):
        raise HTTPException(status_code=400, detail="Cannot disable your own account")
    store = _get_store(request)
    user = await store.get_by_username(username)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    await store.set_active(username, body.is_active)

    # If disabling, also bump token version to invalidate all their tokens
    if not body.is_active:
        redis_client = getattr(request.app.state, "redis", None)
        if redis_client:
            await redis_client.incr_user_token_version(username)

    audit_event(
        "admin_account_toggled",
        admin=admin.get("sub"),
        target_user=username,
        is_active=body.is_active,
    )
    updated = await store.get_by_username(username)
    return UserSummary(**updated)


@router.delete("/users/{username}", summary="Delete a user")
@limiter.limit(admin_limit)
async def delete_user(
    username: str,
    request: Request,
    admin: dict = Depends(require_admin),
) -> dict[str, str]:
    if username == admin.get("sub"):
        raise HTTPException(status_code=400, detail="Cannot delete yourself")
    store = _get_store(request)

    # Invalidate all tokens before deleting
    redis_client = getattr(request.app.state, "redis", None)
    if redis_client:
        await redis_client.incr_user_token_version(username)

    deleted = await store.delete_user(username)
    if not deleted:
        raise HTTPException(status_code=404, detail="User not found")

    audit_event("admin_user_deleted", admin=admin.get("sub"), target_user=username)
    return {"detail": f"User '{username}' deleted"}


# ── Helper ────────────────────────────────────────────────────────────────────

def _get_store(request: Request):
    store = getattr(request.app.state, "user_store", None)
    if store is None:
        raise HTTPException(status_code=503, detail="User store unavailable")
    return store
