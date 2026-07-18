"""
Indices Feed
Fetches 24 major global indices directly from Yahoo Finance chart API with browser-like headers
(bypasses IP blocks and rate limits), falling back to Alpha Vantage ETF proxies if Yahoo fails.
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

# Full list of 24 global indices
INDICES_MAP: dict[str, tuple[str, str]] = {
    "^GSPC":     ("US", "S&P 500"),
    "^NDX":      ("US", "Nasdaq 100"),
    "^DJI":      ("US", "Dow Jones Industrial"),
    "^FTSE":     ("GB", "FTSE 100"),
    "^GDAXI":    ("DE", "DAX"),
    "^N225":     ("JP", "Nikkei 225"),
    "000001.SS": ("CN", "Shanghai Composite"),
    "^NSEI":     ("IN", "Nifty 50"),
    "^BSESN":    ("IN", "BSE Sensex"),
    "^FCHI":     ("FR", "CAC 40"),
    "^AXJO":     ("AU", "ASX 200"),
    "^GSPTSE":   ("CA", "S&P/TSX Composite"),
    "^KS11":     ("KR", "KOSPI"),
    "^HSI":      ("HK", "Hang Seng Index"),
    "^STI":      ("SG", "Straits Times Index"),
    "^BVSP":     ("BR", "Bovespa"),
    "^MXX":      ("MX", "IPC Mexico"),
    "TASI.SR":   ("SA", "Tadawul All Share"),
    "^J203.JO":  ("ZA", "JSE All Share"),
    "IMOEX.ME":  ("RU", "MOEX Russia"),
    "^TWII":     ("TW", "TAIEX"),
    "^KLSE":     ("MY", "FTSE Bursa Malaysia KLCI"),
    "^JKSE":     ("ID", "IDX Composite"),
    "^STOXX50E": ("EU", "Euro Stoxx 50"),
}

# Alpha Vantage ETF proxies (only used if Yahoo direct API fails)
AV_PROXY_MAP: dict[str, str] = {
    "^GSPC": "SPY",
    "^NDX": "QQQ",
    "^DJI": "DIA",
    "^FTSE": "EWU",
    "^GDAXI": "EWG",
    "^N225": "EWJ",
    "^NSEI": "INDA",
    "^HSI": "EWH",
    "^FCHI": "EWQ",
    "^AXJO": "EWA",
}

AV_BASE = "https://www.alphavantage.co/query"


@dataclass
class IndicesFeed:
    db_dsn: str
    poll_interval: int = 60

    async def run(self, stop_event: asyncio.Event) -> None:
        pool: asyncpg.Pool | None = None
        try:
            pool = await asyncpg.create_pool(self.db_dsn, min_size=1, max_size=3)
            logger.info("IndicesFeed started — polling %d indices every %ds", len(INDICES_MAP), self.poll_interval)
            while not stop_event.is_set():
                await self._poll(pool)
                await asyncio.sleep(self.poll_interval)
        except Exception as exc:  # noqa: BLE001
            logger.error("IndicesFeed fatal error: %s", exc)
        finally:
            if pool:
                await pool.close()

    async def _poll(self, pool: asyncpg.Pool) -> None:
        try:
            api_key = os.getenv("ALPHA_VANTAGE_KEY", "")
            data = await asyncio.to_thread(self._fetch_all, api_key)
            updated = 0
            async with pool.acquire() as conn:
                for ticker, (country_iso, name, price, change_pct) in data.items():
                    if price is None:
                        continue
                    await conn.execute(
                        """
                        INSERT INTO indices
                            (ticker, country_iso, name, current_value, change_pct, last_updated)
                        VALUES ($1, $2, $3, $4, $5, NOW())
                        ON CONFLICT (ticker) DO UPDATE SET
                            current_value = EXCLUDED.current_value,
                            change_pct    = EXCLUDED.change_pct,
                            last_updated  = NOW()
                        """,
                        ticker, country_iso, name, price, change_pct,
                    )
                    updated += 1
            logger.info("IndicesFeed updated %d indices", updated)
        except Exception as exc:  # noqa: BLE001
            logger.error("IndicesFeed poll error: %s", exc)

    @staticmethod
    def _fetch_all(api_key: str) -> dict[str, tuple[str, str, float | None, float | None]]:
        result: dict[str, tuple[str, str, float | None, float | None]] = {}

        for ticker, (country_iso, name) in INDICES_MAP.items():
            price, change_pct = IndicesFeed._fetch_yahoo_direct(ticker)
            if price is not None:
                result[ticker] = (country_iso, name, price, change_pct)
                logger.info("Yahoo direct index %s (%s) = %.2f (%.2f%%)", ticker, name, price, change_pct)
            else:
                # Fallback to Alpha Vantage if supported and key is set
                av_symbol = AV_PROXY_MAP.get(ticker)
                if av_symbol and api_key:
                    price, change_pct = IndicesFeed._fetch_av(av_symbol, api_key)
                    if price is not None:
                        result[ticker] = (country_iso, name, price, change_pct)
                        logger.info("AV fallback index %s (%s) = %.2f (%.2f%%)", ticker, name, price, change_pct)
                    else:
                        result[ticker] = (country_iso, name, None, None)
                else:
                    result[ticker] = (country_iso, name, None, None)
            time.sleep(0.5)  # be polite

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
                
                # Check closing prices list as secondary check
                indicators = result.get("indicators", {}).get("quote", [{}])[0]
                close_prices = [c for c in indicators.get("close", []) if c is not None]
                if len(close_prices) >= 2:
                    last = float(close_prices[-1])
                    prev = float(close_prices[-2])
                
                change_pct = ((last - prev) / prev * 100) if prev else 0.0
                return last, round(change_pct, 4)
        except Exception as exc:
            logger.warning("Yahoo direct fetch error for %s: %s", ticker, exc)
            return None, None

    @staticmethod
    def _fetch_av(symbol: str, api_key: str) -> tuple[float | None, float | None]:
        url = f"{AV_BASE}?function=GLOBAL_QUOTE&symbol={symbol}&apikey={api_key}"
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "TradingIntelligence/1.0"}
            )
            with urllib.request.urlopen(req, timeout=10) as response:
                payload = json.loads(response.read())
                quote = payload.get("Global Quote", {})
                price_str = quote.get("05. price", "")
                prev_str  = quote.get("08. previous close", "")
                if price_str:
                    price = float(price_str)
                    prev  = float(prev_str) if prev_str else price
                    change_pct = round((price - prev) / prev * 100, 4) if prev else 0.0
                    return price, change_pct
        except Exception:
            pass
        return None, None
