"""Base class for all notifiers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class BaseNotifier(ABC):
    @abstractmethod
    async def send(self, message: str, payload: dict[str, Any]) -> None:
        """Send an alert. `message` is human-readable; `payload` is structured data."""
