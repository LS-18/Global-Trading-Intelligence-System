"""
Agent router — proxies questions to the agent service via HTTP.

Security additions over v1:
  • Requires 'trader' role or higher (viewer cannot access LLM features).
  • Strict input validation: max length, dangerous pattern stripping.
  • JTI blacklist check before forwarding to agent service.
  • Rate limited to 10 req/min per user (LLM calls are expensive).
  • Session IDs are namespaced to the authenticated user — cannot access other sessions.
"""

import os
import re

import httpx
from fastapi import APIRouter, HTTPException, Request, Depends
from pydantic import BaseModel, field_validator

from auth import get_current_user, require_role
from limiter import limiter, heavy_limit

router = APIRouter()

AGENT_URL = os.getenv("AGENT_SERVICE_URL", "http://agent:8001")

# ── Input constraints ─────────────────────────────────────────────────────────

MAX_QUESTION_LENGTH = 2000
MAX_SYMBOLS         = 20
MAX_SYMBOL_LENGTH   = 20

# Strip prompt-injection attempts (null bytes, escape sequences, ANSI codes)
_SANITIZE_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]|\x1b\[[0-9;]*[a-zA-Z]")


def _sanitize(text: str) -> str:
    return _SANITIZE_RE.sub("", text).strip()


# ── Schemas ───────────────────────────────────────────────────────────────────

class QueryRequest(BaseModel):
    question: str
    symbols: list[str] = []
    session_id: str = ""

    @field_validator("question")
    @classmethod
    def validate_question(cls, v: str) -> str:
        v = _sanitize(v)
        if not v:
            raise ValueError("Question cannot be empty")
        if len(v) > MAX_QUESTION_LENGTH:
            raise ValueError(f"Question too long (max {MAX_QUESTION_LENGTH} characters)")
        return v

    @field_validator("symbols")
    @classmethod
    def validate_symbols(cls, v: list[str]) -> list[str]:
        if len(v) > MAX_SYMBOLS:
            raise ValueError(f"Too many symbols (max {MAX_SYMBOLS})")
        sanitized = []
        for sym in v:
            s = re.sub(r"[^A-Z0-9]", "", sym.upper())
            if s and len(s) <= MAX_SYMBOL_LENGTH:
                sanitized.append(s)
        return sanitized

    @field_validator("session_id")
    @classmethod
    def validate_session_id(cls, v: str) -> str:
        # Only allow alphanumeric, hyphens, underscores
        if v and not re.match(r"^[a-zA-Z0-9\-_]{0,64}$", v):
            raise ValueError("Invalid session_id format")
        return v


class QueryResponse(BaseModel):
    answer: str
    sources: list[str] = []


# ── Dependency: trader or admin ───────────────────────────────────────────────

_require_trader = require_role("trader")


async def _check_token_not_revoked(request: Request, current_user: dict) -> None:
    """Check JTI blacklist and token version before forwarding to agent."""
    redis_client = getattr(request.app.state, "redis", None)
    if not redis_client:
        return
    jti = current_user.get("jti", "")
    if jti and await redis_client.is_jti_blacklisted(jti):
        raise HTTPException(status_code=401, detail="Token has been revoked")
    username = current_user.get("sub", "")
    current_version = await redis_client.get_user_token_version(username)
    if current_user.get("ver", 0) < current_version:
        raise HTTPException(status_code=401, detail="Session invalidated — please log in again")


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post("/query", response_model=QueryResponse, summary="Ask the trading intelligence agent")
@limiter.limit(heavy_limit)
async def query_agent(
    body: QueryRequest,
    request: Request,
    current_user: dict = Depends(_require_trader),   # trader+ only
) -> QueryResponse:
    await _check_token_not_revoked(request, current_user)

    # Force session_id to be scoped to the authenticated user
    session_id = f"chat-{current_user.get('sub', 'default')}"

    async with httpx.AsyncClient(timeout=30) as client:
        try:
            resp = await client.post(
                f"{AGENT_URL}/query",
                json={
                    "question": body.question,
                    "symbols": body.symbols,
                    "session_id": session_id,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return QueryResponse(answer=data["answer"], sources=data.get("sources", []))
        except httpx.HTTPStatusError as exc:
            raise HTTPException(status_code=exc.response.status_code, detail=str(exc)) from exc
        except httpx.RequestError as exc:
            raise HTTPException(status_code=503, detail=f"Agent service unavailable: {exc}") from exc


@router.post("/clear", summary="Clear agent conversation memory")
@limiter.limit(heavy_limit)
async def clear_memory(
    request: Request,
    current_user: dict = Depends(_require_trader),
) -> dict:
    await _check_token_not_revoked(request, current_user)
    session_id = f"chat-{current_user.get('sub', 'default')}"
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            resp = await client.post(f"{AGENT_URL}/clear", json={"session_id": session_id})
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/history/{session_id}", summary="Get agent conversation history")
@limiter.limit(heavy_limit)
async def get_history(
    session_id: str,
    request: Request,
    current_user: dict = Depends(get_current_user),
) -> list[dict]:
    await _check_token_not_revoked(request, current_user)

    # Users can only access their own session; admins can access any
    expected_session_id = f"chat-{current_user.get('sub', '')}"
    if session_id != expected_session_id and current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Unauthorized access to chat session")

    # Validate session_id format to prevent path traversal
    if not re.match(r"^[a-zA-Z0-9\-_]{1,64}$", session_id):
        raise HTTPException(status_code=400, detail="Invalid session_id format")

    async with httpx.AsyncClient(timeout=10) as client:
        try:
            resp = await client.get(f"{AGENT_URL}/history/{session_id}")
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as exc:
            raise HTTPException(status_code=exc.response.status_code, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
