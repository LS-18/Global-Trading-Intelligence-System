"""
Signal Engine
Reads bar/tick events from Redis streams, runs indicators, and writes
signal snapshots back to Redis hashes for the API to query.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, asdict
from typing import Any

from indicators import EMA, RSI, BollingerBands, VWAP, ATR, MACD
from store import RedisStore
from db import DatabaseWriter

logger = logging.getLogger(__name__)

CONSUMER_GROUP = "processing"
CONSUMER_NAME = "engine-1"
BLOCK_MS = 1000  # block on XREAD for up to 1 s


@dataclass
class SignalSnapshot:
    symbol: str
    timestamp_ms: int
    price: float
    ema_short: float | None
    ema_long: float | None
    rsi: float | None
    bb_upper: float | None
    bb_middle: float | None
    bb_lower: float | None
    vwap: float | None
    atr: float | None
    macd_line: float | None
    macd_signal: float | None
    macd_hist: float | None
    signal: str  # "BUY" | "SELL" | "HOLD"
    confidence: float  # 0–1


class SymbolState:
    def __init__(self, symbol: str, ema_short: int, ema_long: int, rsi_period: int) -> None:
        self.symbol = symbol
        self.ema_s = EMA(ema_short)
        self.ema_l = EMA(ema_long)
        self.rsi = RSI(rsi_period)
        self.bb = BollingerBands(period=20)
        self.vwap = VWAP()
        self.atr = ATR(period=14)
        self.macd = MACD(fast=12, slow=26, signal=9)
        self.last_price: float = 0.0

    def update_bar(self, bar: dict[str, Any]) -> SignalSnapshot:
        close = float(bar["close"])
        high = float(bar["high"])
        low = float(bar["low"])
        volume = float(bar["volume"])
        ts = int(bar["open_time_ms"])

        e_s = self.ema_s.update(close)
        e_l = self.ema_l.update(close)
        rsi_val = self.rsi.update(close)
        bb = self.bb.update(close)
        vwap_val = self.vwap.update(high, low, close, volume)
        atr_val = self.atr.update(high, low, close)
        macd_val = self.macd.update(close)
        self.last_price = close

        macd_line = macd_val[0] if macd_val else None
        macd_signal = macd_val[1] if macd_val else None
        macd_hist = macd_val[2] if macd_val else None

        signal, confidence = self._generate_signal(
            close, e_s, e_l, rsi_val, bb, vwap_val, macd_val
        )

        return SignalSnapshot(
            symbol=self.symbol,
            timestamp_ms=ts,
            price=close,
            ema_short=e_s,
            ema_long=e_l,
            rsi=rsi_val,
            bb_upper=bb[0] if bb else None,
            bb_middle=bb[1] if bb else None,
            bb_lower=bb[2] if bb else None,
            vwap=vwap_val,
            atr=atr_val,
            macd_line=macd_line,
            macd_signal=macd_signal,
            macd_hist=macd_hist,
            signal=signal,
            confidence=confidence,
        )

    @staticmethod
    def _generate_signal(
        price: float,
        ema_s: float | None,
        ema_l: float | None,
        rsi: float | None,
        bb: tuple | None,
        vwap: float | None,
        macd: tuple | None,
    ) -> tuple[str, float]:
        """Multi-factor signal scoring with confidence (0–1)."""
        score = 0.0
        factors = 0

        # EMA crossover
        if ema_s is not None and ema_l is not None:
            factors += 1
            if ema_s > ema_l:
                score += 1.0
            elif ema_s < ema_l:
                score -= 1.0

        # RSI
        if rsi is not None:
            factors += 1
            if rsi < 30:
                score += 1.0
            elif rsi > 70:
                score -= 1.0

        # Bollinger Bands
        if bb is not None:
            upper, middle, lower = bb
            factors += 1
            if price < lower:
                score += 1.0
            elif price > upper:
                score -= 1.0

        # VWAP
        if vwap is not None and vwap > 0:
            factors += 1
            if price > vwap:
                score += 0.5
            else:
                score -= 0.5

        # MACD histogram direction
        if macd is not None:
            _line, _sig, hist = macd
            factors += 1
            if hist > 0:
                score += 0.75
            elif hist < 0:
                score -= 0.75

        if factors == 0:
            return "HOLD", 0.0

        normalised = score / factors  # -1 to 1
        confidence = abs(normalised)

        if normalised > 0.3:
            return "BUY", confidence
        if normalised < -0.3:
            return "SELL", confidence
        return "HOLD", confidence


class SignalEngine:
    def __init__(
        self,
        store: RedisStore,
        symbols: list[str],
        rsi_period: int = 14,
        ema_short: int = 9,
        ema_long: int = 21,
        db: "DatabaseWriter | None" = None,
    ) -> None:
        self._store = store
        self._db = db
        self._states = {
            sym: SymbolState(sym, ema_short, ema_long, rsi_period)
            for sym in symbols
        }

    async def run(self, stop_event: asyncio.Event) -> None:
        await self._ensure_consumer_group()
        while not stop_event.is_set():
            try:
                messages = await self._store.read_stream(
                    stream="bars",
                    group=CONSUMER_GROUP,
                    consumer=CONSUMER_NAME,
                    block_ms=BLOCK_MS,
                    count=100,
                )
                if not messages:
                    continue
                for msg_id, fields in messages:
                    await self._process(msg_id, fields)
            except Exception as exc:  # noqa: BLE001
                logger.error("Engine loop error: %s", exc)
                await asyncio.sleep(1)

    async def _process(self, msg_id: str, fields: dict) -> None:
        symbol = fields.get("symbol", "")
        if symbol not in self._states:
            await self._store.ack("bars", CONSUMER_GROUP, msg_id)
            return

        bar = {k: json.loads(v) if v.startswith(("{", "[", '"')) else v for k, v in fields.items()}
        snapshot = self._states[symbol].update_bar(bar)
        snap_dict = asdict(snapshot)

        await self._store.set_hash(
            f"signals:{symbol}",
            {k: str(v) for k, v in snap_dict.items()},
        )
        await self._store.xadd("signal_events", snap_dict)

        # Persist to TimescaleDB (non-blocking, errors logged but not fatal)
        if self._db:
            try:
                await self._db.write_signal(snap_dict)
                await self._db.write_bar(bar)
            except Exception as exc:  # noqa: BLE001
                logger.warning("DB write failed: %s", exc)

        await self._store.ack("bars", CONSUMER_GROUP, msg_id)
        logger.debug("Signal [%s]: %s %.4f", symbol, snapshot.signal, snapshot.confidence)

    async def _ensure_consumer_group(self) -> None:
        try:
            await self._store.create_group("bars", CONSUMER_GROUP)
        except Exception:  # noqa: BLE001
            pass  # group already exists
