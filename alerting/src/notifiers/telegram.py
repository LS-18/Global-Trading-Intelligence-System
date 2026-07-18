"""
Telegram Notifier
Sends Markdown-formatted alert messages via the Telegram Bot API.

Setup:
  1. Create a bot with @BotFather → get TELEGRAM_BOT_TOKEN
  2. Add the bot to a channel/group, or start a chat → get TELEGRAM_CHAT_ID
     (run: curl https://api.telegram.org/bot<TOKEN>/getUpdates to find your chat ID)
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from notifiers.base import BaseNotifier

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"


class TelegramNotifier(BaseNotifier):
    def __init__(self, token: str, chat_id: str) -> None:
        self._token = token
        self._chat_id = chat_id
        self._url = TELEGRAM_API.format(token=token)

    async def send(self, message: str, payload: dict[str, Any]) -> None:
        # Build a clean Markdown message for Telegram
        signal = payload.get("signal", "")
        symbol = payload.get("symbol", "")
        price = payload.get("price", 0)
        confidence = payload.get("confidence", 0)
        rsi = payload.get("rsi")
        atr = payload.get("atr")

        emoji = "🟢" if signal == "BUY" else "🔴"
        lines = [
            f"{emoji} *{signal}* signal — `{symbol}`",
            f"💰 Price: `{price:,.4f}`",
            f"📊 Confidence: `{confidence * 100:.1f}%`",
        ]
        if rsi is not None:
            lines.append(f"📈 RSI: `{rsi:.2f}`")
        if atr is not None:
            lines.append(f"🌊 ATR: `{atr:.4f}`")

        text = "\n".join(lines)

        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                self._url,
                json={
                    "chat_id": self._chat_id,
                    "text": text,
                    "parse_mode": "Markdown",
                },
            )
            resp.raise_for_status()
            logger.info("Telegram alert sent for %s %s", signal, symbol)
