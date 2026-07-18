"""
Risk Calculator
Computes position sizing, stop-loss levels, and portfolio exposure metrics.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class RiskParams:
    account_equity: float        # total account value in quote currency
    risk_per_trade_pct: float    # e.g. 1.0 = 1 % of equity risked per trade
    max_position_pct: float      # e.g. 20.0 = max 20 % of equity in one position
    atr_multiplier: float = 2.0  # stop distance = atr_multiplier * ATR


@dataclass
class PositionSizing:
    symbol: str
    entry_price: float
    stop_price: float
    units: float
    notional: float
    risk_amount: float
    risk_pct: float


def kelly_fraction(win_rate: float, avg_win: float, avg_loss: float) -> float:
    """
    Full Kelly criterion fraction.
    Returns a value in [0, 1]; negative values indicate no edge (return 0).
    """
    if avg_loss == 0:
        return 0.0
    b = avg_win / avg_loss
    f = win_rate - (1 - win_rate) / b
    return max(f, 0.0)


class RiskCalculator:
    def __init__(self, params: RiskParams) -> None:
        self.params = params

    def size_position(
        self,
        symbol: str,
        entry_price: float,
        atr: float,
    ) -> PositionSizing:
        """
        Fixed-fractional position sizing using ATR-based stop.
        stop_price = entry - atr_multiplier * ATR  (long bias)
        """
        stop_distance = self.params.atr_multiplier * atr
        stop_price = entry_price - stop_distance

        risk_amount = self.params.account_equity * (self.params.risk_per_trade_pct / 100)
        units = risk_amount / stop_distance if stop_distance > 0 else 0.0
        notional = units * entry_price

        # Cap at max_position_pct of equity
        max_notional = self.params.account_equity * (self.params.max_position_pct / 100)
        if notional > max_notional:
            units = max_notional / entry_price
            notional = max_notional

        actual_risk = units * stop_distance
        actual_risk_pct = (actual_risk / self.params.account_equity) * 100

        return PositionSizing(
            symbol=symbol,
            entry_price=entry_price,
            stop_price=stop_price,
            units=units,
            notional=notional,
            risk_amount=actual_risk,
            risk_pct=actual_risk_pct,
        )

    def portfolio_heat(self, open_positions: list[PositionSizing]) -> float:
        """Total risk % across all open positions."""
        return sum(p.risk_pct for p in open_positions)
