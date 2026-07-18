"""
Technical Indicators
Pure-Python implementations — no pandas dependency for low-latency use.
"""

from __future__ import annotations

from collections import deque
from typing import Deque


class EMA:
    """Exponential Moving Average."""

    def __init__(self, period: int) -> None:
        self.period = period
        self.k = 2.0 / (period + 1)
        self._value: float | None = None
        self._count = 0

    def update(self, price: float) -> float | None:
        self._count += 1
        if self._value is None:
            self._value = price
        else:
            self._value = price * self.k + self._value * (1 - self.k)
        return self._value if self._count >= self.period else None

    @property
    def value(self) -> float | None:
        return self._value if self._count >= self.period else None


class RSI:
    """Relative Strength Index (Wilder smoothing)."""

    def __init__(self, period: int = 14) -> None:
        self.period = period
        self._gains: Deque[float] = deque(maxlen=period)
        self._losses: Deque[float] = deque(maxlen=period)
        self._prev_price: float | None = None
        self._avg_gain: float | None = None
        self._avg_loss: float | None = None
        self._count = 0

    def update(self, price: float) -> float | None:
        if self._prev_price is None:
            self._prev_price = price
            return None

        change = price - self._prev_price
        self._prev_price = price
        gain = max(change, 0.0)
        loss = max(-change, 0.0)
        self._gains.append(gain)
        self._losses.append(loss)
        self._count += 1

        if self._count < self.period:
            return None

        if self._avg_gain is None:
            self._avg_gain = sum(self._gains) / self.period
            self._avg_loss = sum(self._losses) / self.period
        else:
            self._avg_gain = (self._avg_gain * (self.period - 1) + gain) / self.period
            self._avg_loss = (self._avg_loss * (self.period - 1) + loss) / self.period

        if self._avg_loss == 0:
            return 100.0
        rs = self._avg_gain / self._avg_loss
        return 100 - (100 / (1 + rs))


class VWAP:
    """Intraday Volume-Weighted Average Price (resets each session)."""

    def __init__(self) -> None:
        self._cumulative_tp_vol = 0.0
        self._cumulative_vol = 0.0

    def update(self, high: float, low: float, close: float, volume: float) -> float:
        typical_price = (high + low + close) / 3
        self._cumulative_tp_vol += typical_price * volume
        self._cumulative_vol += volume
        if self._cumulative_vol == 0:
            return close
        return self._cumulative_tp_vol / self._cumulative_vol

    def reset(self) -> None:
        self._cumulative_tp_vol = 0.0
        self._cumulative_vol = 0.0


class BollingerBands:
    """Bollinger Bands (SMA ± n_std * rolling_std)."""

    def __init__(self, period: int = 20, n_std: float = 2.0) -> None:
        self.period = period
        self.n_std = n_std
        self._prices: Deque[float] = deque(maxlen=period)

    def update(self, price: float) -> tuple[float, float, float] | None:
        """Returns (upper, middle, lower) or None if insufficient data."""
        self._prices.append(price)
        if len(self._prices) < self.period:
            return None
        mean = sum(self._prices) / self.period
        variance = sum((p - mean) ** 2 for p in self._prices) / self.period
        std = variance ** 0.5
        return mean + self.n_std * std, mean, mean - self.n_std * std


class ATR:
    """
    Average True Range (Wilder smoothing, same as the original Wilder method).

    True Range = max(high-low, |high-prev_close|, |low-prev_close|)
    ATR(n)     = Wilder EMA of TR over n periods
    """

    def __init__(self, period: int = 14) -> None:
        self.period = period
        self._prev_close: float | None = None
        self._atr: float | None = None
        self._count = 0

    def update(self, high: float, low: float, close: float) -> float | None:
        if self._prev_close is None:
            # First bar — no previous close, TR is just the bar range
            self._prev_close = close
            tr = high - low
        else:
            tr = max(
                high - low,
                abs(high - self._prev_close),
                abs(low - self._prev_close),
            )
            self._prev_close = close

        self._count += 1

        if self._atr is None:
            # Seed with simple average for the first `period` bars
            if not hasattr(self, "_seed_trs"):
                self._seed_trs: list[float] = []
            self._seed_trs.append(tr)
            if len(self._seed_trs) >= self.period:
                self._atr = sum(self._seed_trs) / self.period
                del self._seed_trs
        else:
            # Wilder smoothing: ATR = (ATR_prev * (n-1) + TR) / n
            self._atr = (self._atr * (self.period - 1) + tr) / self.period

        return self._atr

    @property
    def value(self) -> float | None:
        return self._atr


class MACD:
    """
    MACD — Moving Average Convergence Divergence.
    Returns (macd_line, signal_line, histogram) or None while warming up.
    """

    def __init__(
        self,
        fast: int = 12,
        slow: int = 26,
        signal: int = 9,
    ) -> None:
        self._fast = EMA(fast)
        self._slow = EMA(slow)
        self._signal = EMA(signal)

    def update(self, price: float) -> tuple[float, float, float] | None:
        fast_val = self._fast.update(price)
        slow_val = self._slow.update(price)
        if fast_val is None or slow_val is None:
            return None
        macd_line = fast_val - slow_val
        signal_val = self._signal.update(macd_line)
        if signal_val is None:
            return None
        histogram = macd_line - signal_val
        return macd_line, signal_val, histogram


class StochasticRSI:
    """
    Stochastic RSI — normalises RSI into a 0-100 oscillator.
    Returns (k, d) or None while warming up.
    """

    def __init__(
        self,
        rsi_period: int = 14,
        stoch_period: int = 14,
        smooth_k: int = 3,
        smooth_d: int = 3,
    ) -> None:
        self._rsi = RSI(rsi_period)
        self._stoch_period = stoch_period
        self._rsi_window: Deque[float] = deque(maxlen=stoch_period)
        self._k_ema = EMA(smooth_k)
        self._d_ema = EMA(smooth_d)

    def update(self, price: float) -> tuple[float, float] | None:
        rsi_val = self._rsi.update(price)
        if rsi_val is None:
            return None
        self._rsi_window.append(rsi_val)
        if len(self._rsi_window) < self._stoch_period:
            return None
        low_rsi = min(self._rsi_window)
        high_rsi = max(self._rsi_window)
        denom = high_rsi - low_rsi
        raw_k = ((rsi_val - low_rsi) / denom * 100) if denom != 0 else 50.0
        k = self._k_ema.update(raw_k)
        if k is None:
            return None
        d = self._d_ema.update(k)
        if d is None:
            return None
        return k, d
