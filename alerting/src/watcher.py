"""
Alert Watcher
Reads the signal_events Redis stream, applies confidence threshold + per-symbol
cooldown, then dispatches to all registered notifiers.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from typing import TYPE_CHECKING

import redis.asyncio as aioredis

if TYPE_CHECKING:
    from notifiers.base import BaseNotifier

logger = logging.getLogger(__name__)

CONSUMER_GROUP = "alerting"
CONSUMER_NAME = "watcher-1"
BLOCK_MS = 2000
ACTIONABLE_SIGNALS = {"BUY", "SELL"}


class AlertWatcher:
    def __init__(
        self,
        redis_host: str,
        redis_port: int,
        confidence_threshold: float,
        cooldown_seconds: int,
        notifiers: "list[BaseNotifier]",
    ) -> None:
        self._host = redis_host
        self._port = redis_port
        self._password = os.getenv("REDIS_PASSWORD") or None
        self._threshold = confidence_threshold
        self._cooldown = cooldown_seconds
        self._notifiers = notifiers
        self._last_alert: dict[str, float] = {}  # symbol → epoch seconds
        self._redis: aioredis.Redis | None = None

    async def _connect(self) -> None:
        self._redis = aioredis.Redis(
            host=self._host, port=self._port, password=self._password, decode_responses=True
        )
        await self._redis.ping()
        logger.info("AlertWatcher connected to Redis %s:%d", self._host, self._port)

    async def _ensure_group(self) -> None:
        assert self._redis
        try:
            await self._redis.xgroup_create(
                "signal_events", CONSUMER_GROUP, id="$", mkstream=True
            )
        except Exception:  # group already exists
            pass

    async def run(self, stop_event: asyncio.Event) -> None:
        await self._connect()
        await self._ensure_group()

        assert self._redis
        while not stop_event.is_set():
            try:
                resp = await self._redis.xreadgroup(
                    groupname=CONSUMER_GROUP,
                    consumername=CONSUMER_NAME,
                    streams={"signal_events": ">"},
                    count=50,
                    block=BLOCK_MS,
                )
                if not resp:
                    continue

                for _stream, messages in resp:
                    for msg_id, fields in messages:
                        await self._handle(fields)
                        await self._redis.xack("signal_events", CONSUMER_GROUP, msg_id)

            except Exception as exc:  # noqa: BLE001
                logger.error("Watcher loop error: %s", exc)
                await asyncio.sleep(2)

        if self._redis:
            await self._redis.aclose()

    async def _handle(self, fields: dict) -> None:
        try:
            signal_type = fields.get("signal", "HOLD")
            if signal_type not in ACTIONABLE_SIGNALS:
                return

            confidence = float(fields.get("confidence", "0"))
            if confidence < self._threshold:
                return

            symbol = fields.get("symbol", "?")
            now = time.monotonic()

            # Per-symbol cooldown — avoid alert spam
            last = self._last_alert.get(symbol, 0.0)
            if now - last < self._cooldown:
                logger.debug("Cooldown active for %s — skipping alert", symbol)
                return

            self._last_alert[symbol] = now
            price = float(fields.get("price", "0"))
            rsi = fields.get("rsi")
            atr = fields.get("atr")

            message = (
                f"{'🟢' if signal_type == 'BUY' else '🔴'} *{signal_type}* — {symbol}\n"
                f"Price: `{price:,.4f}`\n"
                f"Confidence: `{confidence * 100:.1f}%`\n"
                f"RSI: `{float(rsi):.2f}`\n" if rsi and rsi != "None" else ""
                f"ATR: `{float(atr):.4f}`" if atr and atr != "None" else ""
            )

            payload = {
                "symbol": symbol,
                "signal": signal_type,
                "price": price,
                "confidence": confidence,
                "rsi": float(rsi) if rsi and rsi != "None" else None,
                "atr": float(atr) if atr and atr != "None" else None,
                "timestamp_ms": fields.get("timestamp_ms"),
            }

            logger.info("ALERT %s %s price=%.4f conf=%.2f", signal_type, symbol, price, confidence)

            for notifier in self._notifiers:
                try:
                    await notifier.send(message=message, payload=payload)
                except Exception as exc:  # noqa: BLE001
                    logger.error("Notifier %s failed: %s", type(notifier).__name__, exc)

        except Exception as exc:  # noqa: BLE001
            logger.error("Handle error: %s", exc)
