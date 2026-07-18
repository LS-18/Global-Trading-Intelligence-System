"""
TimescaleDB client for the API service.
Provides read-only queries for:
  - Historical signals + OHLCV bars (existing)
  - Global indices, commodities, countries, impact scores, participant flows (new)
"""

from __future__ import annotations

import logging
from typing import Any

import asyncpg

logger = logging.getLogger(__name__)

# ── Existing queries ───────────────────────────────────────────────────────────

QUERY_SIGNALS = """
SELECT
    extract(epoch FROM time) * 1000  AS timestamp_ms,
    symbol, price,
    ema_short, ema_long, rsi,
    bb_upper, bb_middle, bb_lower,
    vwap, atr, macd_line, macd_signal, macd_hist,
    signal, confidence
FROM signals
WHERE symbol = $1
  AND time >= NOW() - ($2 || ' minutes')::INTERVAL
ORDER BY time ASC
LIMIT $3;
"""

QUERY_BARS = """
SELECT
    extract(epoch FROM time) * 1000  AS timestamp_ms,
    symbol, open, high, low, close, volume
FROM bars
WHERE symbol = $1
  AND time >= NOW() - ($2 || ' minutes')::INTERVAL
ORDER BY time ASC
LIMIT $3;
"""

QUERY_SIGNAL_DISTRIBUTION = """
SELECT signal, COUNT(*) AS count
FROM signals
WHERE symbol = $1
  AND time >= NOW() - ($2 || ' minutes')::INTERVAL
GROUP BY signal;
"""

QUERY_LATEST_SIGNALS = """
SELECT DISTINCT ON (symbol)
    extract(epoch FROM time) * 1000  AS timestamp_ms,
    symbol, price, signal, confidence, rsi, atr
FROM signals
ORDER BY symbol, time DESC;
"""

# ── Geo-intelligence queries ───────────────────────────────────────────────────

QUERY_ALL_COUNTRIES = """
SELECT c.iso_code, c.name, c.region, c.latitude, c.longitude,
       c.primary_index_ticker,
       i.current_value, i.change_pct,
       COALESCE(cs1.net_score, 0)     AS impact_1h,
       COALESCE(cs4.net_score, 0)     AS impact_4h,
       COALESCE(cs24.net_score, 0)    AS impact_24h,
       COALESCE(cs1.article_count, 0) AS articles_1h
FROM countries c
LEFT JOIN indices i ON i.ticker = c.primary_index_ticker
LEFT JOIN country_impact_scores cs1  ON cs1.iso_code = c.iso_code  AND cs1.window_hours = 1
LEFT JOIN country_impact_scores cs4  ON cs4.iso_code = c.iso_code  AND cs4.window_hours = 4
LEFT JOIN country_impact_scores cs24 ON cs24.iso_code = c.iso_code AND cs24.window_hours = 24
ORDER BY c.name;
"""

QUERY_COUNTRY_IMPACT = """
SELECT c.iso_code,
       COALESCE(cs.net_score,     0) AS net_score,
       COALESCE(cs.pos_score,     0) AS pos_score,
       COALESCE(cs.neg_score,     0) AS neg_score,
       COALESCE(cs.article_count, 0) AS article_count
FROM countries c
LEFT JOIN country_impact_scores cs ON cs.iso_code = c.iso_code AND cs.window_hours = $1
ORDER BY ABS(COALESCE(cs.net_score, 0)) DESC;
"""

QUERY_COUNTRY_NEWS = """
SELECT id, headline, source, published_at, sentiment_score, impact_score,
       entities, description, raw_url, category
FROM news_events
WHERE $1 = ANY(country_codes)
  AND published_at >= NOW() - ($2 || ' hours')::INTERVAL
ORDER BY ABS(COALESCE(impact_score, 0)) DESC
LIMIT $3;
"""

QUERY_COUNTRY_INDEX = """
SELECT i.ticker, i.name, i.current_value, i.change_pct, i.last_updated
FROM indices i
WHERE i.country_iso = $1
ORDER BY i.ticker;
"""

QUERY_ALL_INDICES = """
SELECT i.ticker, i.country_iso, i.name, i.current_value, i.change_pct,
       i.last_updated, c.name AS country_name
FROM indices i
LEFT JOIN countries c ON c.iso_code = i.country_iso
WHERE i.current_value IS NOT NULL
ORDER BY i.country_iso, i.ticker;
"""

QUERY_ALL_COMMODITIES = """
SELECT ticker, name, price, unit, change_pct, last_updated
FROM commodities
WHERE price IS NOT NULL
ORDER BY name;
"""

QUERY_PARTICIPANT_FLOWS = """
SELECT market_id, category, net_value, top_bought, top_sold, date, currency
FROM participant_flows
WHERE market_id = $1
  AND date >= CURRENT_DATE - INTERVAL '30 days'
ORDER BY date DESC, category;
"""

QUERY_FLOWS_LATEST = """
SELECT DISTINCT ON (market_id, category)
    market_id, category, net_value, top_bought, top_sold, date, currency
FROM participant_flows
WHERE market_id = $1
ORDER BY market_id, category, date DESC;
"""


class DBClient:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        self._pool = await asyncpg.create_pool(self._dsn, min_size=1, max_size=5)
        logger.info("API DBClient connected to TimescaleDB")

    async def close(self) -> None:
        if self._pool:
            await self._pool.close()

    def _row_to_dict(self, row: asyncpg.Record) -> dict[str, Any]:
        return dict(row)

    # ── Existing read methods ──────────────────────────────────────────────────

    async def get_signal_history(self, symbol: str, minutes: int = 60,
                                 limit: int = 500) -> list[dict[str, Any]]:
        assert self._pool
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(QUERY_SIGNALS, symbol.upper(), str(minutes), limit)
        return [self._row_to_dict(r) for r in rows]

    async def get_bar_history(self, symbol: str, minutes: int = 60,
                              limit: int = 500) -> list[dict[str, Any]]:
        assert self._pool
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(QUERY_BARS, symbol.upper(), str(minutes), limit)
        return [self._row_to_dict(r) for r in rows]

    async def get_signal_distribution(self, symbol: str,
                                      minutes: int = 60) -> list[dict[str, Any]]:
        assert self._pool
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(QUERY_SIGNAL_DISTRIBUTION, symbol.upper(), str(minutes))
        return [self._row_to_dict(r) for r in rows]

    async def get_latest_all_symbols(self) -> list[dict[str, Any]]:
        assert self._pool
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(QUERY_LATEST_SIGNALS)
        return [self._row_to_dict(r) for r in rows]

    # ── New geo read methods ───────────────────────────────────────────────────

    async def get_all_countries(self) -> list[dict[str, Any]]:
        assert self._pool
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(QUERY_ALL_COUNTRIES)
        return [self._row_to_dict(r) for r in rows]

    async def get_country_impact(self, window_hours: int = 1) -> list[dict[str, Any]]:
        assert self._pool
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(QUERY_COUNTRY_IMPACT, window_hours)
        return [self._row_to_dict(r) for r in rows]

    async def get_country_news(self, iso_code: str, window_hours: int = 24,
                               limit: int = 20) -> list[dict[str, Any]]:
        assert self._pool
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(QUERY_COUNTRY_NEWS,
                                    iso_code.upper(), str(window_hours), limit)
        return [self._row_to_dict(r) for r in rows]

    async def get_country_indices(self, iso_code: str) -> list[dict[str, Any]]:
        assert self._pool
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(QUERY_COUNTRY_INDEX, iso_code.upper())
        return [self._row_to_dict(r) for r in rows]

    async def get_all_indices(self) -> list[dict[str, Any]]:
        assert self._pool
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(QUERY_ALL_INDICES)
        return [self._row_to_dict(r) for r in rows]

    async def get_all_commodities(self) -> list[dict[str, Any]]:
        assert self._pool
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(QUERY_ALL_COMMODITIES)
        return [self._row_to_dict(r) for r in rows]

    async def get_participant_flows(self, market_id: str) -> list[dict[str, Any]]:
        assert self._pool
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(QUERY_FLOWS_LATEST, market_id.upper())
        return [self._row_to_dict(r) for r in rows]
