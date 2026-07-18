"""
Commodities Feed
Uses direct Yahoo Finance chart API queries with browser-like User-Agent headers,
falling back to Alpha Vantage dedicated commodity endpoints if Yahoo fails.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import urllib.request
from dataclasses import dataclass

import asyncpg

logger = logging.getLogger(__name__)

# Commodity futures → (display_name, unit)
COMMODITIES_MAP: dict[str, tuple[str, str]] = {
    "GC=F":  ("Gold",            "USD/oz"),
    "SI=F":  ("Silver",          "USD/oz"),
    "CL=F":  ("WTI Crude Oil",   "USD/bbl"),
    "BZ=F":  ("Brent Crude Oil", "USD/bbl"),
    "NG=F":  ("Natural Gas",     "USD/MMBtu"),
    "HG=F":  ("Copper",          "USD/lb"),
    "ZW=F":  ("Wheat",           "USD/bu"),
    "ZC=F":  ("Corn",            "USD/bu"),
    "ZS=F":  ("Soybeans",        "USD/bu"),
    "PL=F":  ("Platinum",        "USD/oz"),
    "PA=F":  ("Palladium",       "USD/oz"),
    "RB=F":  ("RBOB Gasoline",   "USD/gal"),
}

# Alpha Vantage function names for fallback (only WTI, BRENT, NATURAL_GAS, COPPER, WHEAT, CORN)
AV_COMMODITY_MAP: dict[str, str] = {
    "CL=F": "WTI",
    "BZ=F": "BRENT",
    "NG=F": "NATURAL_GAS",
    "HG=F": "COPPER",
    "ZW=F": "WHEAT",
    "ZC=F": "CORN",
}

AV_BASE = "https://www.alphavantage.co/query"


@dataclass
class CommoditiesFeed:
    db_dsn: str
    poll_interval: int = 300  # 5 minutes

    async def run(self, stop_event: asyncio.Event) -> None:
        pool: asyncpg.Pool | None = None
        try:
            pool = await asyncpg.create_pool(self.db_dsn, min_size=1, max_size=3)
            logger.info("CommoditiesFeed started — polling %d commodities every %ds",
                        len(COMMODITIES_MAP), self.poll_interval)
            while not stop_event.is_set():
                await self._poll(pool)
                await asyncio.sleep(self.poll_interval)
        except Exception as exc:  # noqa: BLE001
            logger.error("CommoditiesFeed fatal error: %s", exc)
        finally:
            if pool:
                await pool.close()

    async def _poll(self, pool: asyncpg.Pool) -> None:
        try:
            api_key = os.getenv("ALPHA_VANTAGE_KEY", "")
            data = await asyncio.to_thread(self._fetch_all, api_key)
            updated = 0
            async with pool.acquire() as conn:
                for ticker, (name, unit, price, change_pct) in data.items():
                    if price is None:
                        continue
                    await conn.execute(
                        """
                        INSERT INTO commodities
                            (ticker, name, price, unit, change_pct, last_updated)
                        VALUES ($1, $2, $3, $4, $5, NOW())
                        ON CONFLICT (ticker) DO UPDATE SET
                            price        = EXCLUDED.price,
                            change_pct   = EXCLUDED.change_pct,
                            last_updated = NOW()
                        """,
                        ticker, name, price, unit, change_pct,
                    )
                    updated += 1
            logger.info("CommoditiesFeed updated %d commodities", updated)
        except Exception as exc:  # noqa: BLE001
            logger.error("CommoditiesFeed poll error: %s", exc)

    @staticmethod
    def _fetch_all(api_key: str) -> dict[str, tuple[str, str, float | None, float | None]]:
        result: dict[str, tuple[str, str, float | None, float | None]] = {}

        for ticker, (name, unit) in COMMODITIES_MAP.items():
            price, change_pct = CommoditiesFeed._fetch_yahoo_direct(ticker)
            if price is not None:
                result[ticker] = (name, unit, price, change_pct)
                logger.info("Yahoo direct commodity %s (%s) = %.4f (%.2f%%)", ticker, name, price, change_pct)
            else:
                av_fn = AV_COMMODITY_MAP.get(ticker)
                if av_fn and api_key:
                    price, change_pct = CommoditiesFeed._fetch_av(av_fn, api_key)
                    if price is not None:
                        result[ticker] = (name, unit, price, change_pct)
                        logger.info("AV fallback commodity %s (%s) = %.4f (%.2f%%)", ticker, name, price, change_pct)
                    else:
                        result[ticker] = (name, unit, None, None)
                else:
                    result[ticker] = (name, unit, None, None)
            time.sleep(0.5)

        return result

    @staticmethod
    def _fetch_yahoo_direct(ticker: str) -> tuple[float | None, float | None]:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?range=2d&interval=1d"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            }
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                data = json.loads(response.read())
                if not data.get("chart", {}).get("result"):
                    return None, None
                result = data["chart"]["result"][0]
                meta = result["meta"]
                
                last = float(meta["regularMarketPrice"])
                prev = float(meta["chartPreviousClose"]) if "chartPreviousClose" in meta else last
                
                indicators = result.get("indicators", {}).get("quote", [{}])[0]
                close_prices = [c for c in indicators.get("close", []) if c is not None]
                if len(close_prices) >= 2:
                    last = float(close_prices[-1])
                    prev = float(close_prices[-2])
                
                change_pct = ((last - prev) / prev * 100) if prev else 0.0
                return last, round(change_pct, 4)
        except Exception:
            return None, None

    @staticmethod
    def _fetch_av(function: str, api_key: str) -> tuple[float | None, float | None]:
        url = f"{AV_BASE}?function={function}&interval=daily&apikey={api_key}"
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "TradingIntelligence/1.0"}
            )
            with urllib.request.urlopen(req, timeout=10) as response:
                payload = json.loads(response.read())
                rows = payload.get("data", [])
                if len(rows) >= 2:
                    last = float(rows[0]["value"])
                    prev = float(rows[1]["value"])
                    change_pct = round((last - prev) / prev * 100, 4) if prev else 0.0
                    return last, change_pct
                elif len(rows) == 1:
                    return float(rows[0]["value"]), 0.0
        except Exception:
            pass
        return None, None
