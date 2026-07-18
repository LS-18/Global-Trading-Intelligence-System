"""
Data Loader — fetches OHLCV bars from TimescaleDB or Binance REST API
for use in backtests.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
import asyncpg

from engine import Bar

logger = logging.getLogger(__name__)

BINANCE_KLINES_URL = "https://api.binance.com/api/v3/klines"

INTERVAL_MAP = {
    "1m": 1, "5m": 5, "15m": 15, "30m": 30,
    "1h": 60, "4h": 240, "1d": 1440,
}


async def load_from_db(
    dsn: str,
    symbol: str,
    start_ms: int,
    end_ms: int,
) -> list[Bar]:
    pool = await asyncpg.create_pool(dsn, min_size=1, max_size=3)
    rows = await pool.fetch(
        """
        SELECT
            extract(epoch FROM time) * 1000 AS ts,
            open, high, low, close, volume
        FROM bars
        WHERE symbol = $1
          AND time BETWEEN to_timestamp($2::float/1000) AND to_timestamp($3::float/1000)
        ORDER BY time ASC
        """,
        symbol.upper(), start_ms, end_ms,
    )
    await pool.close()
    return [
        Bar(
            timestamp_ms=int(r["ts"]),
            open=float(r["open"]),
            high=float(r["high"]),
            low=float(r["low"]),
            close=float(r["close"]),
            volume=float(r["volume"]),
        )
        for r in rows
    ]


async def load_from_binance(
    symbol: str,
    interval: str = "1h",
    limit: int = 1000,
) -> list[Bar]:
    """Fetch up to 1000 bars directly from Binance public API."""
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(
            BINANCE_KLINES_URL,
            params={"symbol": symbol.replace("/", ""), "interval": interval, "limit": limit},
        )
        resp.raise_for_status()
        return [
            Bar(
                timestamp_ms=int(row[0]),
                open=float(row[1]),
                high=float(row[2]),
                low=float(row[3]),
                close=float(row[4]),
                volume=float(row[5]),
            )
            for row in resp.json()
        ]
