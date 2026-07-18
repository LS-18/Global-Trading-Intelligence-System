"""
Shared data models for the ingestion service.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any


@dataclass
class TickEvent:
    symbol: str
    price: float
    quantity: float
    timestamp_ms: int
    source: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BarEvent:
    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    open_time_ms: int
    close_time_ms: int
    source: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
