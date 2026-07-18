"""
Agent Service — LLM-powered trading intelligence agent
Exposes a /query endpoint; enriches questions with live signal context
from Redis before sending to the LLM.
"""

import logging
import os

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers import query
from redis_client import RedisClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("agent")


@asynccontextmanager
async def lifespan(app: FastAPI):
    redis = RedisClient(
        host=os.getenv("REDIS_HOST", "redis"),
        port=int(os.getenv("REDIS_PORT", "6379")),
    )
    await redis.connect()
    app.state.redis = redis

    # TimescaleDB pool initialization
    db_dsn = os.getenv("TIMESCALEDB_DSN", "")
    if db_dsn.startswith("postgresql://"):
        body = db_dsn[len("postgresql://"):]
        if "@" in body:
            auth_part, host_part = body.rsplit("@", 1)
            if ":" in auth_part:
                user, password = auth_part.split(":", 1)
                import urllib.parse
                encoded_password = urllib.parse.quote_plus(password)
                db_dsn = f"postgresql://{user}:{encoded_password}@{host_part}"

    app.state.db_pool = None
    if db_dsn:
        try:
            import asyncpg
            app.state.db_pool = await asyncpg.create_pool(db_dsn, min_size=1, max_size=5)
            logger.info("Agent TimescaleDB connection pool ready")
        except Exception as exc:
            logger.warning("Agent TimescaleDB unavailable: %s", exc)

    logger.info("Agent service started")
    yield
    if app.state.db_pool:
        await app.state.db_pool.close()
    await redis.close()
    logger.info("Agent service stopped")


app = FastAPI(
    title="Trading Intelligence Agent",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(query.router)
