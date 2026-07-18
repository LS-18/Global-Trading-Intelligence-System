"""
News Feed
Polls global financial RSS feeds (Yahoo Finance, CNBC) to pull news stories,
parses the headlines and metadata, and inserts them into the TimescaleDB
`news_events` table for downstream NLP processing.
"""

from __future__ import annotations

import asyncio
import logging
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime
import email.utils

import httpx
import asyncpg

logger = logging.getLogger(__name__)

# RSS Feed URLs to poll
FEEDS = [
    {"url": "https://finance.yahoo.com/news/rssindex", "source": "Yahoo Finance", "category": "macro"},
    {"url": "https://search.cnbc.com/rs/search/combined/feed/rss.xml", "source": "CNBC", "category": "macro"},
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}


@dataclass
class NewsFeed:
    db_dsn: str
    poll_interval: int = 180  # Poll every 3 minutes

    async def run(self, stop_event: asyncio.Event) -> None:
        pool: asyncpg.Pool | None = None
        try:
            pool = await asyncpg.create_pool(self.db_dsn, min_size=1, max_size=2)
            logger.info("NewsFeed started — polling RSS feeds every %ds", self.poll_interval)
            while not stop_event.is_set():
                await self._poll(pool)
                await asyncio.sleep(self.poll_interval)
        except Exception as exc:  # noqa: BLE001
            logger.error("NewsFeed fatal error: %s", exc)
        finally:
            if pool:
                await pool.close()

    async def _poll(self, pool: asyncpg.Pool) -> None:
        async with httpx.AsyncClient(headers=HEADERS, timeout=10) as client:
            for feed in FEEDS:
                try:
                    logger.debug("Polling news feed: %s", feed["url"])
                    resp = await client.get(feed["url"])
                    resp.raise_for_status()
                    await self._parse_and_store(pool, resp.text, feed["source"], feed["category"])
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Failed to poll news feed %s: %s", feed["source"], exc)

    async def _parse_and_store(self, pool: asyncpg.Pool, xml_content: str, source: str, category: str) -> None:
        try:
            root = ET.fromstring(xml_content)
        except Exception as exc:
            logger.warning("Failed to parse XML for %s: %s", source, exc)
            return

        channel = root.find("channel")
        if channel is None:
            return

        items = channel.findall("item")
        inserted = 0

        async with pool.acquire() as conn:
            for item in items:
                title_node = item.find("title")
                link_node = item.find("link")
                pub_date_node = item.find("pubDate")
                desc_node = item.find("description")

                if title_node is None or link_node is None:
                    continue

                headline = title_node.text or ""
                raw_url = link_node.text or ""
                description = desc_node.text or "" if desc_node is not None else ""

                if not headline or not raw_url:
                    continue

                # Parse publication date
                published_at = datetime.utcnow()
                if pub_date_node is not None and pub_date_node.text:
                    try:
                        parsed_date = email.utils.parsedate_to_datetime(pub_date_node.text)
                        published_at = parsed_date.replace(tzinfo=None) # Keep naive UTC
                    except Exception:  # noqa: BLE001
                        pass

                # Store news event if it doesn't exist
                try:
                    res = await conn.execute(
                        """
                        INSERT INTO news_events (headline, source, published_at, raw_url, description, category)
                        VALUES ($1, $2, $3, $4, $5, $6)
                        ON CONFLICT (raw_url) DO NOTHING
                        """,
                        headline, source, published_at, raw_url, description, category
                    )
                    if "1" in res:  # If row was inserted
                        inserted += 1
                except Exception as exc:  # noqa: BLE001
                    logger.debug("Database error inserting news: %s", exc)

        if inserted > 0:
            logger.info("NewsFeed inserted %d new articles from %s", inserted, source)
