"""
Backtesting Engine
Replays historical OHLCV bars through the same signal engine used in production,
simulates trades, and computes performance metrics.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


# ── Data structures ───────────────────────────────────────────────────────────

@dataclass
class Bar:
    timestamp_ms: int
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass
class Trade:
    symbol: str
    entry_time: int
    exit_time: int
    side: str          # "long" | "short"
    entry_price: float
    exit_price: float
    amount: float
    pnl: float
    pnl_pct: float
    exit_reason: str   # "signal" | "stop_loss" | "take_profit" | "end_of_data"


@dataclass
class BacktestResult:
    symbol: str
    total_bars: int
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    total_pnl: float
    total_pnl_pct: float
    max_drawdown_pct: float
    sharpe_ratio: float
    avg_trade_pnl_pct: float
    best_trade_pct: float
    worst_trade_pct: float
    trades: list[Trade] = field(default_factory=list)


# ── Indicator state (same logic as production, self-contained copy) ───────────

class _EMA:
    def __init__(self, period: int) -> None:
        self.k = 2.0 / (period + 1)
        self._v: float | None = None
        self._c = 0
        self.period = period

    def update(self, p: float) -> float | None:
        self._c += 1
        self._v = p if self._v is None else p * self.k + self._v * (1 - self.k)
        return self._v if self._c >= self.period else None


class _RSI:
    def __init__(self, period: int = 14) -> None:
        self.period = period
        self._prev: float | None = None
        self._ag: float | None = None
        self._al: float | None = None
        self._gains: list[float] = []
        self._losses: list[float] = []

    def update(self, p: float) -> float | None:
        if self._prev is None:
            self._prev = p
            return None
        chg = p - self._prev
        self._prev = p
        g, l = max(chg, 0.0), max(-chg, 0.0)
        self._gains.append(g)
        self._losses.append(l)
        if len(self._gains) < self.period:
            return None
        if self._ag is None:
            self._ag = sum(self._gains[-self.period:]) / self.period
            self._al = sum(self._losses[-self.period:]) / self.period
        else:
            self._ag = (self._ag * (self.period - 1) + g) / self.period
            self._al = (self._al * (self.period - 1) + l) / self.period
        if self._al == 0:
            return 100.0
        return 100 - 100 / (1 + self._ag / self._al)


class _ATR:
    def __init__(self, period: int = 14) -> None:
        self.period = period
        self._prev_close: float | None = None
        self._atr: float | None = None
        self._seed: list[float] = []

    def update(self, high: float, low: float, close: float) -> float | None:
        tr = (
            high - low if self._prev_close is None
            else max(high - low, abs(high - self._prev_close), abs(low - self._prev_close))
        )
        self._prev_close = close
        if self._atr is None:
            self._seed.append(tr)
            if len(self._seed) >= self.period:
                self._atr = sum(self._seed) / self.period
        else:
            self._atr = (self._atr * (self.period - 1) + tr) / self.period
        return self._atr


# ── Signal generator ──────────────────────────────────────────────────────────

class SignalGenerator:
    def __init__(self, ema_short: int = 9, ema_long: int = 21, rsi_period: int = 14) -> None:
        self.ema_s = _EMA(ema_short)
        self.ema_l = _EMA(ema_long)
        self.rsi = _RSI(rsi_period)
        self.atr = _ATR(14)

    def update(self, bar: Bar) -> tuple[str, float, float | None]:
        """Returns (signal, confidence, atr)."""
        e_s = self.ema_s.update(bar.close)
        e_l = self.ema_l.update(bar.close)
        rsi_val = self.rsi.update(bar.close)
        atr_val = self.atr.update(bar.high, bar.low, bar.close)

        score, factors = 0.0, 0
        if e_s is not None and e_l is not None:
            factors += 1
            score += 1.0 if e_s > e_l else -1.0
        if rsi_val is not None:
            factors += 1
            if rsi_val < 30:
                score += 1.0
            elif rsi_val > 70:
                score -= 1.0

        if factors == 0:
            return "HOLD", 0.0, atr_val
        n = score / factors
        conf = abs(n)
        if n > 0.3:
            return "BUY", conf, atr_val
        if n < -0.3:
            return "SELL", conf, atr_val
        return "HOLD", conf, atr_val


# ── Backtest engine ───────────────────────────────────────────────────────────

class BacktestEngine:
    def __init__(
        self,
        symbol: str,
        initial_capital: float = 10_000.0,
        risk_per_trade_pct: float = 1.0,
        atr_stop_multiplier: float = 2.0,
        take_profit_multiplier: float = 3.0,
        confidence_threshold: float = 0.5,
        ema_short: int = 9,
        ema_long: int = 21,
        rsi_period: int = 14,
    ) -> None:
        self.symbol = symbol
        self.initial_capital = initial_capital
        self.capital = initial_capital
        self.risk_pct = risk_per_trade_pct
        self.atr_stop_mult = atr_stop_multiplier
        self.tp_mult = take_profit_multiplier
        self.conf_threshold = confidence_threshold
        self._gen = SignalGenerator(ema_short, ema_long, rsi_period)

    def run(self, bars: list[Bar]) -> BacktestResult:
        trades: list[Trade] = []
        equity_curve: list[float] = [self.initial_capital]
        position: dict | None = None

        for bar in bars:
            signal, confidence, atr = self._gen.update(bar)

            # Check exit conditions for open position
            if position is not None:
                closed, reason = self._check_exit(position, bar, signal, confidence)
                if closed:
                    trade = self._close_position(position, bar.close, bar.timestamp_ms, reason)
                    trades.append(trade)
                    self.capital += trade.pnl
                    equity_curve.append(self.capital)
                    position = None

            # Enter new position if no current position
            if position is None and confidence >= self.conf_threshold and atr and atr > 0:
                if signal == "BUY":
                    position = self._open_position("long", bar, atr)
                elif signal == "SELL":
                    position = self._open_position("short", bar, atr)

        # Close any open position at end of data
        if position is not None and bars:
            last = bars[-1]
            trade = self._close_position(position, last.close, last.timestamp_ms, "end_of_data")
            trades.append(trade)
            self.capital += trade.pnl

        return self._compute_metrics(trades, equity_curve, len(bars))

    def _open_position(self, side: str, bar: Bar, atr: float) -> dict:
        stop_dist = self.atr_stop_mult * atr
        risk_amount = self.capital * (self.risk_pct / 100)
        amount = risk_amount / stop_dist if stop_dist > 0 else 0.0

        stop_price = (
            bar.close - stop_dist if side == "long" else bar.close + stop_dist
        )
        tp_price = (
            bar.close + self.tp_mult * stop_dist if side == "long"
            else bar.close - self.tp_mult * stop_dist
        )
        return {
            "side": side,
            "entry_price": bar.close,
            "entry_time": bar.timestamp_ms,
            "amount": amount,
            "stop_price": stop_price,
            "tp_price": tp_price,
        }

    def _check_exit(
        self, pos: dict, bar: Bar, signal: str, confidence: float
    ) -> tuple[bool, str]:
        side = pos["side"]
        if side == "long":
            if bar.low <= pos["stop_price"]:
                return True, "stop_loss"
            if bar.high >= pos["tp_price"]:
                return True, "take_profit"
            if signal == "SELL" and confidence >= self.conf_threshold:
                return True, "signal"
        else:  # short
            if bar.high >= pos["stop_price"]:
                return True, "stop_loss"
            if bar.low <= pos["tp_price"]:
                return True, "take_profit"
            if signal == "BUY" and confidence >= self.conf_threshold:
                return True, "signal"
        return False, ""

    def _close_position(
        self, pos: dict, exit_price: float, exit_time: int, reason: str
    ) -> Trade:
        side = pos["side"]
        if side == "long":
            raw_pnl = (exit_price - pos["entry_price"]) * pos["amount"]
        else:
            raw_pnl = (pos["entry_price"] - exit_price) * pos["amount"]
        pnl_pct = (exit_price / pos["entry_price"] - 1) * 100 * (1 if side == "long" else -1)
        return Trade(
            symbol=self.symbol,
            entry_time=pos["entry_time"],
            exit_time=exit_time,
            side=side,
            entry_price=pos["entry_price"],
            exit_price=exit_price,
            amount=pos["amount"],
            pnl=raw_pnl,
            pnl_pct=pnl_pct,
            exit_reason=reason,
        )

    def _compute_metrics(
        self, trades: list[Trade], equity: list[float], total_bars: int
    ) -> BacktestResult:
        if not trades:
            return BacktestResult(
                symbol=self.symbol, total_bars=total_bars, total_trades=0,
                winning_trades=0, losing_trades=0, win_rate=0.0,
                total_pnl=0.0, total_pnl_pct=0.0, max_drawdown_pct=0.0,
                sharpe_ratio=0.0, avg_trade_pnl_pct=0.0,
                best_trade_pct=0.0, worst_trade_pct=0.0, trades=[],
            )

        wins = [t for t in trades if t.pnl > 0]
        losses = [t for t in trades if t.pnl <= 0]
        pnls = [t.pnl for t in trades]
        pnl_pcts = [t.pnl_pct for t in trades]
        total_pnl = sum(pnls)
        total_pnl_pct = (self.capital / self.initial_capital - 1) * 100

        # Max drawdown
        peak = equity[0]
        max_dd = 0.0
        for e in equity:
            if e > peak:
                peak = e
            dd = (peak - e) / peak * 100
            if dd > max_dd:
                max_dd = dd

        # Annualised Sharpe (daily returns, 252 trading days)
        sharpe = 0.0
        if len(pnl_pcts) > 1:
            mean = sum(pnl_pcts) / len(pnl_pcts)
            variance = sum((x - mean) ** 2 for x in pnl_pcts) / len(pnl_pcts)
            std = math.sqrt(variance) if variance > 0 else 0
            sharpe = (mean / std * math.sqrt(252)) if std > 0 else 0.0

        return BacktestResult(
            symbol=self.symbol,
            total_bars=total_bars,
            total_trades=len(trades),
            winning_trades=len(wins),
            losing_trades=len(losses),
            win_rate=len(wins) / len(trades) * 100,
            total_pnl=round(total_pnl, 4),
            total_pnl_pct=round(total_pnl_pct, 4),
            max_drawdown_pct=round(max_dd, 4),
            sharpe_ratio=round(sharpe, 4),
            avg_trade_pnl_pct=round(sum(pnl_pcts) / len(pnl_pcts), 4),
            best_trade_pct=round(max(pnl_pcts), 4),
            worst_trade_pct=round(min(pnl_pcts), 4),
            trades=trades,
        )
