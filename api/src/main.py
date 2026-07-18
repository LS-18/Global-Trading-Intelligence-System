"""
API Service — FastAPI gateway
Exposes REST endpoints and a WebSocket stream for the frontend and external clients.

Security additions over v1:
  • SecurityHeadersMiddleware: injects HSTS, CSP, X-Frame-Options, etc.
  • RequestIDMiddleware: attaches a unique UUID to every request for tracing.
  • CORS: narrowed to explicit methods and headers (no more wildcard).
  • app.state.token_blacklist, account_lockout, refresh_family available to routes.
  • Startup validates JWT_SECRET_KEY before accepting any traffic.
"""

import logging
import os
import uuid

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
import asyncpg

from routers import signals, market, agent, health, history, execution
from routers.geo import router as geo_router
from routers.auth_router import router as auth_router
from routers.admin import router as admin_router
from routers.news import router as news_router

from redis_client import RedisClient
from db_client import DBClient
from user_store import UserStore
from limiter import limiter
from security import TokenBlacklist, AccountLockout, RefreshFamilyStore, audit_event

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("api")


# ── Security Headers Middleware ───────────────────────────────────────────────

_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "   # Vite dev needs inline; tighten for prod
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "img-src 'self' data: blob:; "
    "connect-src 'self' wss: ws:; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self';"
)

_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "X-XSS-Protection": "1; mode=block",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=(), payment=()",
    "Content-Security-Policy": _CSP,
    # Only sent over HTTPS (nginx/load-balancer should add this on TLS termination too)
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains; preload",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Appends security headers to every outgoing HTTP response."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        for header, value in _SECURITY_HEADERS.items():
            response.headers[header] = value
        return response


# ── Request ID Middleware ─────────────────────────────────────────────────────

class RequestIDMiddleware(BaseHTTPMiddleware):
    """Attaches a unique X-Request-ID header to every request and response."""

    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    # ── Redis ──────────────────────────────────────────────────────────────
    redis = RedisClient(
        host=os.getenv("REDIS_HOST", "redis"),
        port=int(os.getenv("REDIS_PORT", "6379")),
        password=os.getenv("REDIS_PASSWORD"),
    )
    await redis.connect()
    app.state.redis = redis

    # ── Security services (backed by Redis) ───────────────────────────────
    app.state.token_blacklist   = TokenBlacklist(redis.redis)
    app.state.account_lockout   = AccountLockout(redis.redis)
    app.state.refresh_family    = RefreshFamilyStore(redis.redis)

    # ── TimescaleDB ────────────────────────────────────────────────────────
    raw_dsn = os.getenv("TIMESCALEDB_DSN", "")
    db_dsn = raw_dsn
    if raw_dsn.startswith("postgresql://"):
        body = raw_dsn[len("postgresql://"):]
        if "@" in body:
            auth_part, host_part = body.rsplit("@", 1)
            if ":" in auth_part:
                user, password = auth_part.split(":", 1)
                import urllib.parse
                encoded_password = urllib.parse.quote_plus(password)
                db_dsn = f"postgresql://{user}:{encoded_password}@{host_part}"

    app.state.db = None
    app.state.user_store = None
    if db_dsn:
        try:
            pool = await asyncpg.create_pool(db_dsn, min_size=2, max_size=10)
            db = DBClient(dsn=db_dsn)
            await db.connect()
            app.state.db = db
            user_store = UserStore(pool=pool)
            await user_store.migrate()
            app.state.user_store = user_store
            logger.info("TimescaleDB + UserStore ready")
        except Exception as exc:  # noqa: BLE001
            logger.warning("TimescaleDB unavailable: %s — history/auth disabled", exc)

    audit_event("api_started", version="3.0.0")
    logger.info("API service started (security hardened)")
    yield

    if app.state.db:
        await app.state.db.close()
    await redis.close()
    audit_event("api_stopped")
    logger.info("API service stopped")


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Trading Intelligence API",
    version="3.0.0",
    description="Real-time trading signals, market data, AI agent, and execution interface.",
    lifespan=lifespan,
    # Disable automatic OpenAPI schema in production to reduce attack surface
    docs_url="/docs" if os.getenv("APP_ENV", "production") != "production" else None,
    redoc_url="/redoc" if os.getenv("APP_ENV", "production") != "production" else None,
)

# ── Middleware (order matters — last added = outermost) ───────────────────────

# Rate limiter
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

# Security headers (runs on every response)
app.add_middleware(SecurityHeadersMiddleware)

# Request tracing
app.add_middleware(RequestIDMiddleware)

# CORS — explicit allowlist (no wildcards)
_ALLOWED_ORIGINS = os.getenv(
    "CORS_ORIGINS", "http://localhost:5173,http://localhost:80,http://localhost"
).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _ALLOWED_ORIGINS],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-Requested-With",
        "X-Request-ID",
        "Accept",
        "Origin",
    ],
    expose_headers=["X-Request-ID"],
    max_age=600,
)

# ── Routers ───────────────────────────────────────────────────────────────────

# Public
app.include_router(health.router,    prefix="/health",         tags=["Health"])
app.include_router(auth_router,      prefix="/api/v1/auth",    tags=["Auth"])

# Protected
app.include_router(signals.router,   prefix="/api/v1/signals", tags=["Signals"])
app.include_router(market.router,    prefix="/api/v1/market",  tags=["Market"])
app.include_router(agent.router,     prefix="/api/v1/agent",   tags=["Agent"])
app.include_router(history.router,   prefix="/api/v1/history", tags=["History"])
app.include_router(execution.router, prefix="/api/v1/execution", tags=["Execution"])

# Admin / Specialist
app.include_router(admin_router,     prefix="/api/v1/admin",   tags=["Admin"])
app.include_router(news_router,      prefix="/api/v1/news",    tags=["News"])
app.include_router(geo_router,       prefix="/api/v1/geo",     tags=["Geo"])
