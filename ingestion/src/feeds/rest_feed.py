"""
REST Feed
Polls a REST market-data endpoint on a fixed interval for OHLCV candles
and publishes normalised bar events to Redis.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

import httpx

from models import BarEvent

if TYPE_CHECKING:
    from publisher import RedisPublisher

logger = logging.getLogger(__name__)


@dataclass
class RestFeed:
    base_url: str
    symbols: list[str]
    publisher: "RedisPublisher"
    interval_seconds: int = 60

    async def run(self, stop_event: asyncio.Event) -> None:
        logger.info(
            "REST feed polling every %ds for %s",
            self.interval_seconds,
            self.symbols,
        )
        first_poll = True
        async with httpx.AsyncClient(base_url=self.base_url, timeout=10) as client:
            while not stop_event.is_set():
                for symbol in self.symbols:
                    try:
                        limit = 100 if first_poll else 2
                        bars = await self._fetch_candles(client, symbol, limit=limit)
                        for bar in bars:
                            await self.publisher.publish("bars", bar.to_dict())
                    except Exception as exc:  # noqa: BLE001
                        logger.error("REST fetch error [%s]: %s", symbol, exc)
                first_poll = False
                await asyncio.sleep(self.interval_seconds)

    async def _fetch_candles(
        self,
        client: httpx.AsyncClient,
        symbol: str,
        limit: int = 1,
    ) -> list[BarEvent]:
        resp = await client.get(
            "/api/v3/klines",
            params={"symbol": symbol, "interval": "1m", "limit": limit},
        )
        resp.raise_for_status()
        results = []
        for row in resp.json():
            results.append(
                BarEvent(
                    symbol=symbol,
                    open=float(row[1]),
                    high=float(row[2]),
                    low=float(row[3]),
                    close=float(row[4]),
                    volume=float(row[5]),
                    open_time_ms=int(row[0]),
                    close_time_ms=int(row[6]),
                    source="binance_rest",
                )
            )
        return results
