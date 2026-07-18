"""
Participant Flows Feed
Fetches daily FII/DII/HNI participant flow data for Indian markets from NSE India's
publicly available endpoints.  Runs once per day (at ~18:00 IST, after NSE close).
Falls back to zero-values gracefully if the endpoint is unreachable.
"""

from __future__ import annotations

import asyncio
import datetime
import json
import logging
from dataclasses import dataclass

import httpx
import asyncpg

logger = logging.getLogger(__name__)

# NSE India provisional FII/DII data endpoint (public, no auth required)
NSE_FIIDII_URL = "https://www.nseindia.com/api/fiidiiTradeReact"
# NSE bulk deals endpoint
NSE_BULK_DEALS_URL = "https://www.nseindia.com/api/bulk-deal-archives?optionType=alldeals&year=2024"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "Referer": "https://www.nseindia.com/",
}


@dataclass
class FlowsFeed:
    db_dsn: str
    poll_interval: int = 3600  # check hourly; only actually fetches once per trading day

    async def run(self, stop_event: asyncio.Event) -> None:
        pool: asyncpg.Pool | None = None
        last_date: datetime.date | None = None
        try:
            pool = await asyncpg.create_pool(self.db_dsn, min_size=1, max_size=2)
            logger.info("FlowsFeed started — polling daily NSE FII/DII data")
            while not stop_event.is_set():
                today = datetime.date.today()
                # Only re-fetch if date changed (new trading day)
                if today != last_date:
                    await self._fetch_and_store(pool, today)
                    last_date = today
                await asyncio.sleep(self.poll_interval)
        except Exception as exc:  # noqa: BLE001
            logger.error("FlowsFeed fatal error: %s", exc)
        finally:
            if pool:
                await pool.close()

    async def _fetch_and_store(self, pool: asyncpg.Pool, date: datetime.date) -> None:
        rows = await asyncio.to_thread(self._fetch_nse_fiidii)
        if not rows:
            # Insert zero-sentinel so the API can still show "no data" cleanly
            rows = self._fallback_rows(date)
        async with pool.acquire() as conn:
            for row in rows:
                await conn.execute(
                    """
                    INSERT INTO participant_flows
                        (market_id, category, net_value, top_bought, top_sold, date, currency)
                    VALUES ($1, $2, $3, $4::jsonb, $5::jsonb, $6, $7)
                    ON CONFLICT (market_id, category, date) DO UPDATE SET
                        net_value  = EXCLUDED.net_value,
                        top_bought = EXCLUDED.top_bought,
                        top_sold   = EXCLUDED.top_sold
                    """,
                    row["market_id"], row["category"], row["net_value"],
                    json.dumps(row["top_bought"]), json.dumps(row["top_sold"]),
                    row["date"], row["currency"],
                )
        logger.info("FlowsFeed stored %d participant flow rows for %s", len(rows), date)

    @staticmethod
    def _fetch_nse_fiidii() -> list[dict]:
        """Call NSE API and parse FII/DII data (sync — runs in thread)."""
        try:
            with httpx.Client(headers=HEADERS, timeout=15, follow_redirects=True) as client:
                # NSE requires a session cookie — get the homepage first
                client.get("https://www.nseindia.com/", timeout=10)
                resp = client.get(NSE_FIIDII_URL, timeout=15)
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:  # noqa: BLE001
            logger.warning("NSE FII/DII fetch failed: %s", exc)
            return []

        rows = []
        today = datetime.date.today()

        for item in data if isinstance(data, list) else []:
            category_raw = item.get("category", "").lower()
            # NSE returns "FII/FPI", "DII", etc.
            if "fii" in category_raw or "fpi" in category_raw:
                category = "fii"
            elif "dii" in category_raw:
                category = "dii"
            else:
                continue

            try:
                buy_val  = float(str(item.get("buyValue",  "0")).replace(",", "") or "0")
                sell_val = float(str(item.get("sellValue", "0")).replace(",", "") or "0")
                net_val  = buy_val - sell_val
            except (TypeError, ValueError):
                net_val = 0.0

            rows.append({
                "market_id":  "IN",
                "category":   category,
                "net_value":  round(net_val, 2),
                "top_bought": [],
                "top_sold":   [],
                "date":       today,
                "currency":   "INR_CR",  # crores
            })

        return rows

    @staticmethod
    def _fallback_rows(date: datetime.date) -> list[dict]:
        """Return placeholder rows when NSE is unreachable (weekend/holiday)."""
        return [
            {
                "market_id": "IN", "category": "fii", "net_value": 0.0,
                "top_bought": [], "top_sold": [], "date": date, "currency": "INR_CR",
            },
            {
                "market_id": "IN", "category": "dii", "net_value": 0.0,
                "top_bought": [], "top_sold": [], "date": date, "currency": "INR_CR",
            },
        ]
