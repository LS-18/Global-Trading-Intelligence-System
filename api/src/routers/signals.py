"""
Signals router — REST + WebSocket endpoints for trading signals.
"""

import asyncio
import json
import os
from typing import Any

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect, Query, Depends
from auth import get_current_user
from limiter import limiter, protected_limit

router = APIRouter()

SYMBOLS = os.getenv("SYMBOLS", "BTCUSDT,ETHUSDT,SOLUSDT").split(",")


@router.get("", summary="Get latest signals for all tracked symbols")
@limiter.limit(protected_limit)
async def get_all_signals(
    request: Request,
    _user: dict = Depends(get_current_user),
) -> list[dict[str, Any]]:
    redis = request.app.state.redis
    return await redis.get_all_signals(SYMBOLS)


@router.get("/{symbol}", summary="Get latest signal for a specific symbol")
@limiter.limit(protected_limit)
async def get_signal(
    symbol: str,
    request: Request,
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    redis = request.app.state.redis
    data = await redis.get_hash(f"signals:{symbol.upper()}")
    if not data:
        return {"symbol": symbol.upper(), "signal": "NO_DATA"}
    return data


@router.get("/history/events", summary="Get recent signal events stream")
@limiter.limit(protected_limit)
async def get_signal_history(
    request: Request,
    count: int = Query(default=50, ge=1, le=500),
    _user: dict = Depends(get_current_user),
) -> list[dict[str, Any]]:
    redis = request.app.state.redis
    return await redis.xread_latest("signal_events", count=count)


@router.websocket("/ws")
@limiter.exempt
async def signals_ws(websocket: WebSocket):
    """
    Push latest signals to connected clients every second.
    Clients receive a JSON array of signal snapshots.
    """
    redis = websocket.app.state.redis
    await websocket.accept()
    try:
        while True:
            signals = await redis.get_all_signals(SYMBOLS)
            await websocket.send_text(json.dumps(signals))
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        pass
