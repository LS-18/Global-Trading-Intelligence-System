"""
History router — queries TimescaleDB for historical signals and OHLCV bars.
Falls back gracefully when the DB is not configured.
"""
from typing import Any

from fastapi import APIRouter, Request, Query, HTTPException, Depends
from auth import get_current_user
from limiter import limiter, protected_limit

router = APIRouter()


def _get_db(request: Request):
    db = getattr(request.app.state, "db", None)
    if db is None:
        raise HTTPException(
            status_code=503,
            detail="Historical data unavailable — TIMESCALEDB_DSN not configured.",
        )
    return db


@router.get(
    "/signals/{symbol}",
    summary="Historical signal snapshots for a symbol",
)
@limiter.limit(protected_limit)
async def signal_history(
    symbol: str,
    request: Request,
    minutes: int = Query(default=60, ge=1, le=43200, description="Look-back window in minutes"),
    limit: int = Query(default=500, ge=1, le=5000),
    _user: dict = Depends(get_current_user),
) -> list[dict[str, Any]]:
    db = _get_db(request)
    return await db.get_signal_history(symbol, minutes=minutes, limit=limit)


@router.get(
    "/bars/{symbol}",
    summary="Historical OHLCV bars for a symbol",
)
@limiter.limit(protected_limit)
async def bar_history(
    symbol: str,
    request: Request,
    minutes: int = Query(default=60, ge=1, le=43200),
    limit: int = Query(default=500, ge=1, le=5000),
    _user: dict = Depends(get_current_user),
) -> list[dict[str, Any]]:
    db = _get_db(request)
    return await db.get_bar_history(symbol, minutes=minutes, limit=limit)


@router.get(
    "/distribution/{symbol}",
    summary="Signal distribution (BUY/SELL/HOLD counts) for a symbol",
)
@limiter.limit(protected_limit)
async def signal_distribution(
    symbol: str,
    request: Request,
    minutes: int = Query(default=60, ge=1, le=43200),
    _user: dict = Depends(get_current_user),
) -> list[dict[str, Any]]:
    db = _get_db(request)
    return await db.get_signal_distribution(symbol, minutes=minutes)


@router.get(
    "/latest",
    summary="Most recent signal for every tracked symbol (from DB)",
)
@limiter.limit(protected_limit)
async def latest_all(
    request: Request,
    _user: dict = Depends(get_current_user),
) -> list[dict[str, Any]]:
    db = _get_db(request)
    return await db.get_latest_all_symbols()
