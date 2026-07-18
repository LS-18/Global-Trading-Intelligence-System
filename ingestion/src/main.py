"""
Ingestion Service — entry point
Collects market data from:
  - Binance WebSocket (real-time crypto ticks)
  - Binance REST (OHLCV bars)
  - yfinance (global indices, every 60 s)
  - yfinance (commodities, every 5 min)
  - NSE India (FII/DII participant flows, once per trading day)
All data is published to Redis streams or persisted directly to TimescaleDB.
"""

import asyncio
import logging
import os
import signal

from feeds.websocket_feed import WebSocketFeed
from feeds.rest_feed import RestFeed
from feeds.indices_feed import IndicesFeed
from feeds.commodities_feed import CommoditiesFeed
from feeds.flows_feed import FlowsFeed
from feeds.news_feed import NewsFeed
from publisher import RedisPublisher

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("ingestion")


async def main() -> None:
    publisher = RedisPublisher(
        host=os.getenv("REDIS_HOST", "redis"),
        port=int(os.getenv("REDIS_PORT", "6379")),
    )
    await publisher.connect()

    raw_dsn = os.getenv(
        "TIMESCALEDB_DSN",
        "postgresql://trader:traderpass@timescaledb:5432/trading",
    )
    db_dsn = raw_dsn
    if raw_dsn.startswith("postgresql://"):
        body = raw_dsn[len("postgresql://"):]
        if "@" in body:
            auth_part, host_part = body.rsplit("@", 1)
            if ":" in auth_part:
                user, password = auth_part.split(":", 1)
                import urllib.parse
                encoded_password = urllib.parse.quote_plus(password)
                db_dsn = f"postgresql://{user}:{encoded_password}@{host_part}"


    ws_feed = WebSocketFeed(
        url=os.getenv("WS_FEED_URL", "wss://stream.binance.com:9443/ws"),
        symbols=os.getenv("SYMBOLS", "BTCUSDT,ETHUSDT,SOLUSDT").split(","),
        publisher=publisher,
    )

    rest_feed = RestFeed(
        base_url=os.getenv("REST_FEED_URL", "https://api.binance.com"),
        symbols=os.getenv("SYMBOLS", "BTCUSDT,ETHUSDT,SOLUSDT").split(","),
        publisher=publisher,
        interval_seconds=int(os.getenv("REST_POLL_INTERVAL", "60")),
    )

    indices_feed = IndicesFeed(
        db_dsn=db_dsn,
        poll_interval=int(os.getenv("INDICES_POLL_INTERVAL", "60")),
    )

    commodities_feed = CommoditiesFeed(
        db_dsn=db_dsn,
        poll_interval=int(os.getenv("COMMODITIES_POLL_INTERVAL", "300")),
    )

    flows_feed = FlowsFeed(
        db_dsn=db_dsn,
        poll_interval=int(os.getenv("FLOWS_POLL_INTERVAL", "3600")),
    )

    news_feed = NewsFeed(
        db_dsn=db_dsn,
        poll_interval=int(os.getenv("NEWS_POLL_INTERVAL", "180")),
    )

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def _shutdown(sig: signal.Signals) -> None:
        logger.info("Received %s — shutting down ingestion service", sig.name)
        stop_event.set()

    for s in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(s, _shutdown, s)

    logger.info("Ingestion service starting …")
    await asyncio.gather(
        ws_feed.run(stop_event),
        rest_feed.run(stop_event),
        indices_feed.run(stop_event),
        commodities_feed.run(stop_event),
        flows_feed.run(stop_event),
        news_feed.run(stop_event),
    )
    await publisher.close()
    logger.info("Ingestion service stopped.")


if __name__ == "__main__":
    asyncio.run(main())
