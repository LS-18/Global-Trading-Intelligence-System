"""
WebSocket Feed
Connects to a streaming market-data endpoint (default: Binance combined stream)
and publishes normalised tick events to Redis.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import websockets
from websockets.exceptions import ConnectionClosedError, ConnectionClosedOK

from models import TickEvent

if TYPE_CHECKING:
    from publisher import RedisPublisher

logger = logging.getLogger(__name__)

RECONNECT_DELAY_SECONDS = 5
MAX_RECONNECT_DELAY_SECONDS = 60


@dataclass
class WebSocketFeed:
    url: str
    symbols: list[str]
    publisher: "RedisPublisher"
    _subscriptions: list[str] = field(init=False, default_factory=list)

    def __post_init__(self) -> None:
        # Build Binance combined-stream path: <sym>@trade/<sym>@trade …
        # WS_FEED_URL may be wss://stream.binance.com:9443/ws or without /ws
        # The combined stream endpoint is /stream?streams=... (sibling of /ws)
        base = self.url.rstrip("/")
        if base.endswith("/ws"):
            base = base[:-3]  # strip trailing /ws → wss://stream.binance.com:9443
        streams = "/".join(f"{s.lower()}@trade" for s in self.symbols)
        self._stream_url = f"{base}/stream?streams={streams}"

    async def run(self, stop_event: asyncio.Event) -> None:
        delay = RECONNECT_DELAY_SECONDS
        while not stop_event.is_set():
            try:
                logger.info("Connecting to WebSocket: %s", self._stream_url)
                async with websockets.connect(
                    self._stream_url,
                    ping_interval=20,
                    ping_timeout=10,
                ) as ws:
                    delay = RECONNECT_DELAY_SECONDS  # reset on success
                    await self._consume(ws, stop_event)
            except (ConnectionClosedError, ConnectionClosedOK) as exc:
                logger.warning("WebSocket closed: %s", exc)
            except Exception as exc:  # noqa: BLE001
                logger.error("WebSocket error: %s", exc)
            if not stop_event.is_set():
                logger.info("Reconnecting in %ds …", delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, MAX_RECONNECT_DELAY_SECONDS)

    async def _consume(
        self,
        ws: websockets.WebSocketClientProtocol,
        stop_event: asyncio.Event,
    ) -> None:
        async for raw in ws:
            if stop_event.is_set():
                break
            try:
                data = json.loads(raw)
                event = self._parse(data)
                if event:
                    await self.publisher.publish("ticks", event.to_dict())
            except Exception as exc:  # noqa: BLE001
                logger.debug("Parse error: %s | raw=%s", exc, raw[:200])

    @staticmethod
    def _parse(data: dict) -> TickEvent | None:
        """Map Binance trade stream payload → TickEvent."""
        payload = data.get("data", data)
        if payload.get("e") != "trade":
            return None
        return TickEvent(
            symbol=payload["s"],
            price=float(payload["p"]),
            quantity=float(payload["q"]),
            timestamp_ms=int(payload["T"]),
            source="binance_ws",
        )
