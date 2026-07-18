"""
Alerting Service — entry point
Subscribes to the Redis signal_events stream and fires alerts
when a high-confidence BUY or SELL signal is detected.

Supported channels:
  - Telegram bot message
  - Generic outbound webhook (POST JSON)
"""

import asyncio
import logging
import os
import signal

from watcher import AlertWatcher
from notifiers.telegram import TelegramNotifier
from notifiers.webhook import WebhookNotifier

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("alerting")


async def main() -> None:
    notifiers = []

    tg_token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    tg_chat = os.getenv("TELEGRAM_CHAT_ID", "")
    if tg_token and tg_chat:
        notifiers.append(TelegramNotifier(token=tg_token, chat_id=tg_chat))
        logger.info("Telegram notifier enabled")

    webhook_url = os.getenv("ALERT_WEBHOOK_URL", "")
    if webhook_url:
        notifiers.append(WebhookNotifier(url=webhook_url))
        logger.info("Webhook notifier enabled: %s", webhook_url)

    if not notifiers:
        logger.warning(
            "No notifiers configured — set TELEGRAM_BOT_TOKEN+TELEGRAM_CHAT_ID "
            "or ALERT_WEBHOOK_URL to enable alerts. Running in dry-run mode."
        )

    watcher = AlertWatcher(
        redis_host=os.getenv("REDIS_HOST", "redis"),
        redis_port=int(os.getenv("REDIS_PORT", "6379")),
        confidence_threshold=float(os.getenv("ALERT_CONFIDENCE_THRESHOLD", "0.65")),
        cooldown_seconds=int(os.getenv("ALERT_COOLDOWN_SECONDS", "300")),
        notifiers=notifiers,
    )

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def _shutdown(sig: signal.Signals) -> None:
        logger.info("Received %s — shutting down alerting service", sig.name)
        stop_event.set()

    for s in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(s, _shutdown, s)

    logger.info("Alerting service starting …")
    await watcher.run(stop_event)
    logger.info("Alerting service stopped.")


if __name__ == "__main__":
    asyncio.run(main())
