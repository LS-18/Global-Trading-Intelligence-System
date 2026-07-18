"""
Impact Scorer
Reads NLP-enriched news_events rows and aggregates per-country impact scores
over rolling time windows (1 h, 4 h, 24 h).  Results are written into the
country_impact_scores table which the API and world map read from.

Runs as a background async task in the processing service every 60 s.
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Any

logger = logging.getLogger(__name__)

WINDOWS = [1, 4, 24]  # hours


class ImpactScorer:
    """
    Aggregate news NLP scores into per-country choropleth data.
    """

    def __init__(self, db: Any, interval_seconds: int = 60) -> None:
        self._db = db
        self._interval = interval_seconds

    async def run(self, stop_event: asyncio.Event) -> None:
        logger.info("ImpactScorer started (interval=%ds)", self._interval)
        while not stop_event.is_set():
            try:
                for window in WINDOWS:
                    await self._aggregate(window)
            except Exception as exc:  # noqa: BLE001
                logger.error("ImpactScorer error: %s", exc)
            await asyncio.sleep(self._interval)

    async def _aggregate(self, window_hours: int) -> None:
        rows = await self._db.get_news_for_impact(window_hours=window_hours, limit=2000)
        if not rows:
            return

        # Accumulate per-country
        country_pos:   defaultdict[str, float] = defaultdict(float)
        country_neg:   defaultdict[str, float] = defaultdict(float)
        country_count: defaultdict[str, int]   = defaultdict(int)

        for row in rows:
            codes = row.get("country_codes") or []
            impact = float(row.get("impact_score") or 0)
            if not codes or impact == 0:
                continue

            per_country = impact / len(codes)  # split impact across tagged countries
            for iso in codes:
                if impact > 0:
                    country_pos[iso] += per_country
                else:
                    country_neg[iso] += per_country  # already negative
                country_count[iso] += 1

        all_isos = set(country_pos) | set(country_neg)
        for iso in all_isos:
            pos   = round(country_pos[iso],  2)
            neg   = round(country_neg[iso],  2)
            net   = round(pos + neg,          2)
            count = country_count[iso]
            await self._db.upsert_country_impact(
                iso_code=iso,
                window_hours=window_hours,
                net_score=net,
                pos_score=pos,
                neg_score=neg,
                article_count=count,
            )

        logger.debug("ImpactScorer: window=%dh updated %d countries", window_hours, len(all_isos))
