"""
News router — fetches headlines from NewsAPI and caches in Redis.
Falls back to an empty list if NEWS_API_KEY is not set.
Cache TTL: 5 minutes per category.
"""
import json
import logging
import os
import time
from typing import Any

import httpx
from fastapi import APIRouter, Depends, Request

from auth import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter()

NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")
NEWS_BASE_URL = "https://newsapi.org/v2"
CACHE_TTL = 300  # 5 minutes

# Category → NewsAPI query params
CATEGORY_QUERIES: dict[str, dict] = {
    "news":        {"q": "economy OR fed OR inflation OR GDP", "language": "en", "pageSize": 14},
    "oil":         {"q": "oil crude brent WTI OPEC energy", "language": "en", "pageSize": 10},
    "commodities": {"q": "gold silver copper wheat commodities", "language": "en", "pageSize": 10},
    "indices":     {"q": "S&P500 NIKKEI FTSE DAX stock market index", "language": "en", "pageSize": 10},
    "crypto":      {"q": "bitcoin ethereum crypto blockchain", "language": "en", "pageSize": 10},
}


def _score_article(title: str, description: str) -> tuple[str, int]:
    """Simple keyword sentiment scoring → (sentiment, score)."""
    text = (title + " " + (description or "")).lower()
    pos_words = ["rise", "rises", "gain", "surges", "beats", "optimism", "rally",
                 "strong", "high", "record", "growth", "positive", "boost"]
    neg_words = ["fall", "falls", "drop", "slump", "concern", "weak", "low",
                 "contraction", "negative", "risk", "pressure", "decline", "cut"]
    pos = sum(1 for w in pos_words if w in text)
    neg = sum(1 for w in neg_words if w in text)
    raw = (pos - neg) * 12
    raw = max(-100, min(100, raw))
    if raw > 10:
        return "pos", raw
    if raw < -10:
        return "neg", raw
    return "neu", raw


def _article_to_item(article: dict[str, Any], minutes_ago: int) -> dict[str, Any]:
    title = article.get("title") or ""
    description = article.get("description") or ""
    source = article.get("source", {}).get("name", "")
    sentiment, score = _score_article(title, description)
    return {
        "m": minutes_ago,
        "tag": source[:8].upper() if source else "NEWS",
        "h": title[:120],
        "s": sentiment,
        "score": score,
        "url": article.get("url", ""),
        "description": description[:300],
    }


async def _fetch_category(category: str) -> list[dict[str, Any]]:
    if not NEWS_API_KEY:
        return []
    params = {**CATEGORY_QUERIES[category], "apiKey": NEWS_API_KEY, "sortBy": "publishedAt"}
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            resp = await client.get(f"{NEWS_BASE_URL}/everything", params=params)
            resp.raise_for_status()
            articles = resp.json().get("articles", [])
            now_ms = time.time() * 1000
            items = []
            for art in articles:
                published = art.get("publishedAt", "")
                try:
                    import datetime
                    dt = datetime.datetime.fromisoformat(published.replace("Z", "+00:00"))
                    minutes_ago = int((time.time() - dt.timestamp()) / 60)
                except Exception:
                    minutes_ago = 0
                items.append(_article_to_item(art, minutes_ago))
            return items
        except Exception as exc:
            logger.warning("NewsAPI fetch failed for %s: %s", category, exc)
            return []


@router.get("/{category}", summary="Get news headlines for a category")
async def get_news(
    category: str,
    request: Request,
    _user: dict = Depends(get_current_user),
) -> list[dict[str, Any]]:
    if category not in CATEGORY_QUERIES:
        return []

    redis = request.app.state.redis
    cache_key = f"news:cache:{category}"

    # Try cache first
    if redis.redis:
        cached = await redis.redis.get(cache_key)
        if cached:
            try:
                return json.loads(cached)
            except Exception:
                pass

    # Fetch fresh data
    items = await _fetch_category(category)

    # Cache result
    if items and redis.redis:
        await redis.redis.setex(cache_key, CACHE_TTL, json.dumps(items))

    return items
