"""
Market router — serves recent tick and bar data from Redis streams.
"""
from typing import Any

from fastapi import APIRouter, Request, Query, Depends
from auth import get_current_user
from limiter import limiter, protected_limit

router = APIRouter()


@router.get("/ticks", summary="Get recent tick events")
@limiter.limit(protected_limit)
async def get_ticks(
    request: Request,
    count: int = Query(default=100, ge=1, le=1000),
    _user: dict = Depends(get_current_user),
) -> list[dict[str, Any]]:
    redis = request.app.state.redis
    return await redis.xread_latest("ticks", count=count)


@router.get("/bars", summary="Get recent OHLCV bar events")
@limiter.limit(protected_limit)
async def get_bars(
    request: Request,
    count: int = Query(default=100, ge=1, le=1000),
    _user: dict = Depends(get_current_user),
) -> list[dict[str, Any]]:
    redis = request.app.state.redis
    return await redis.xread_latest("bars", count=count)
