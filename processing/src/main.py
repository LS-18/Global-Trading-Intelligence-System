"""
Processing Service — entry point
Reads tick/bar events from Redis streams, computes technical indicators,
generates signals, persists to TimescaleDB, and also runs:
  - NLPWorker: enriches raw news_events with entity/sentiment/country tags
  - ImpactScorer: aggregates per-country impact scores for the world map
"""

import asyncio
import logging
import os
import signal

from engine import SignalEngine
from store import RedisStore
from db import DatabaseWriter
from nlp import NLPWorker
from impact_scorer import ImpactScorer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("processing")


async def main() -> None:
    store = RedisStore(
        host=os.getenv("REDIS_HOST", "redis"),
        port=int(os.getenv("REDIS_PORT", "6379")),
    )
    await store.connect()

    db: DatabaseWriter | None = None
    raw_dsn = os.getenv("TIMESCALEDB_DSN", "")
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

    if db_dsn:
        db = DatabaseWriter(dsn=db_dsn)
        try:
            await db.connect()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not connect to TimescaleDB: %s — continuing without persistence", exc)
            db = None

    engine = SignalEngine(
        store=store,
        symbols=os.getenv("SYMBOLS", "BTCUSDT,ETHUSDT,SOLUSDT").split(","),
        rsi_period=int(os.getenv("RSI_PERIOD", "14")),
        ema_short=int(os.getenv("EMA_SHORT", "9")),
        ema_long=int(os.getenv("EMA_LONG", "21")),
        db=db,
    )

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def _shutdown(sig: signal.Signals) -> None:
        logger.info("Received %s — shutting down processing service", sig.name)
        stop_event.set()

    for s in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(s, _shutdown, s)

    logger.info("Processing service starting …")

    tasks = [engine.run(stop_event)]

    if db:
        nlp_worker = NLPWorker(
            db=db,
            interval_seconds=int(os.getenv("NLP_WORKER_INTERVAL", "30")),
        )
        impact_scorer = ImpactScorer(
            db=db,
            interval_seconds=int(os.getenv("IMPACT_SCORE_INTERVAL", "60")),
        )
        tasks.append(nlp_worker.run(stop_event))
        tasks.append(impact_scorer.run(stop_event))
        logger.info("NLPWorker + ImpactScorer started")
    else:
        logger.warning("No TimescaleDB — NLPWorker and ImpactScorer disabled")

    await asyncio.gather(*tasks)

    if db:
        await db.close()
    await store.close()
    logger.info("Processing service stopped.")


if __name__ == "__main__":
    asyncio.run(main())
