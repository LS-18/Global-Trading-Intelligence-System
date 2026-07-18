"""
Webhook Notifier
POSTs a JSON payload to any HTTP endpoint.
Compatible with Slack incoming webhooks, Discord webhooks, n8n, Zapier, etc.

For Slack: set ALERT_WEBHOOK_URL to your Slack incoming webhook URL.
  Payload auto-adapts to Slack's {text: ...} format.
For Discord: set ALERT_WEBHOOK_URL to your Discord webhook URL.
  Payload auto-adapts to Discord's {content: ...} format.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from notifiers.base import BaseNotifier

logger = logging.getLogger(__name__)


class WebhookNotifier(BaseNotifier):
    def __init__(self, url: str) -> None:
        self._url = url
        self._is_slack = "hooks.slack.com" in url
        self._is_discord = "discord.com/api/webhooks" in url

    async def send(self, message: str, payload: dict[str, Any]) -> None:
        if self._is_slack:
            body = {"text": message.replace("*", "").replace("`", "")}
        elif self._is_discord:
            body = {"content": message.replace("*", "**").replace("`", "`")}
        else:
            # Generic JSON — includes full structured payload
            body = {"message": message, "data": payload}

        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(self._url, json=body)
            resp.raise_for_status()
            logger.info(
                "Webhook alert sent to %s for %s %s",
                self._url[:40],
                payload.get("signal"),
                payload.get("symbol"),
            )
