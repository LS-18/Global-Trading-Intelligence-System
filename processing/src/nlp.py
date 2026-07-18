"""
NLP Worker
Reads unprocessed news_events rows from TimescaleDB, performs:
  1. Entity extraction (companies, countries, commodities) via curated keyword maps
  2. Sentiment scoring (-1 to +1) using a finance-tuned lexicon
  3. Country code tagging
Then writes results back via update_news_nlp().

Design: keyword/rule-based so the container stays lightweight (~0 MB model weight).
Architecture supports swapping in FinBERT later by replacing _sentiment() and _entities().
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

# ── Finance sentiment lexicon ──────────────────────────────────────────────────

POS_WORDS = {
    "surge", "surges", "surged", "rally", "rallies", "rallied",
    "rise", "rises", "rose", "gain", "gains", "gained", "soar", "soars", "soared",
    "beat", "beats", "beats", "outperform", "outperforms", "optimism", "bullish",
    "strong", "stronger", "strength", "high", "highs", "record", "boom", "booms",
    "growth", "grows", "positive", "boost", "boosts", "jump", "jumps", "jumped",
    "advance", "advances", "rebound", "rebounds", "recover", "recovery", "upgrade",
    "upgraded", "expansion", "profit", "profits", "revenue", "revenues", "exceed",
    "exceeds", "exceeded", "expectations", "stable", "stability", "improve", "improves",
    "improvement", "accelerate", "accelerates", "approved", "approval",
}

NEG_WORDS = {
    "fall", "falls", "fell", "drop", "drops", "dropped", "slump", "slumps", "slumped",
    "decline", "declines", "declined", "tumble", "tumbles", "tumbled",
    "crash", "crashes", "crashed", "plunge", "plunges", "plunged",
    "concern", "concerns", "worry", "worries", "risk", "risks", "threat", "threats",
    "weak", "weaker", "weakness", "low", "lows", "contraction", "contracts",
    "negative", "pressure", "pressures", "cut", "cuts", "cutting",
    "downgrade", "downgrades", "downgraded", "miss", "misses", "missed",
    "tariff", "tariffs", "sanction", "sanctions", "ban", "bans", "banned",
    "crisis", "crises", "recession", "default", "defaults", "defaulted",
    "inflation", "stagflation", "layoffs", "layoff", "bankruptcy", "bankrupt",
    "sell-off", "selloff", "downside", "bearish", "loss", "losses", "warning",
}

# Intensifiers and negations
INTENSIFIERS = {"very", "highly", "sharply", "significantly", "dramatically", "massively"}
NEGATIONS    = {"not", "no", "never", "neither", "nor", "without", "despite", "against"}

# ── Entity → country mapping ───────────────────────────────────────────────────

COMPANY_COUNTRY: dict[str, str] = {
    # US
    "apple": "US", "microsoft": "US", "google": "US", "alphabet": "US",
    "amazon": "US", "tesla": "US", "nvidia": "US", "meta": "US",
    "jpmorgan": "US", "goldman sachs": "US", "morgan stanley": "US",
    "berkshire": "US", "exxon": "US", "chevron": "US", "pfizer": "US",
    "fed": "US", "federal reserve": "US", "fomc": "US", "sec": "US",
    "wall street": "US", "nasdaq": "US", "dow jones": "US", "s&p": "US",
    # UK
    "hsbc": "GB", "bp": "GB", "shell": "GB", "barclays": "GB",
    "lloyds": "GB", "unilever": "GB", "bank of england": "GB", "boe": "GB",
    # Germany
    "volkswagen": "DE", "bmw": "DE", "siemens": "DE", "deutsche bank": "DE",
    "bayer": "DE", "allianz": "DE", "sap": "DE", "bundesbank": "DE",
    # Japan
    "toyota": "JP", "sony": "JP", "honda": "JP", "softbank": "JP",
    "panasonic": "JP", "boj": "JP", "bank of japan": "JP", "nikkei": "JP",
    # China
    "alibaba": "CN", "tencent": "CN", "baidu": "CN", "xiaomi": "CN",
    "huawei": "CN", "pboc": "CN", "people's bank of china": "CN",
    "shanghai": "CN", "shenzhen": "CN",
    # India
    "reliance": "IN", "tata": "IN", "infosys": "IN", "wipro": "IN",
    "hdfc": "IN", "icici": "IN", "rbi": "IN", "reserve bank of india": "IN",
    "sensex": "IN", "nifty": "IN", "sebi": "IN", "bse": "IN", "nse": "IN",
    "adani": "IN", "mahindra": "IN",
    # France
    "lvmh": "FR", "airbus": "FR", "totalenergies": "FR", "bnp paribas": "FR",
    "ecb": "EU", "european central bank": "EU",
    # Australia
    "rio tinto": "AU", "bhp": "AU", "rba": "AU", "reserve bank of australia": "AU",
    # Korea
    "samsung": "KR", "sk hynix": "KR", "hyundai": "KR", "lg": "KR",
    # Commodities / macro
    "opec": "SA", "aramco": "SA",
}

COUNTRY_KEYWORDS: dict[str, list[str]] = {
    "US": ["united states", "usa", "america", "american", "washington"],
    "GB": ["uk", "britain", "british", "london", "england", "sterling", "pound"],
    "DE": ["germany", "german", "berlin", "frankfurt", "euro"],
    "JP": ["japan", "japanese", "tokyo", "osaka", "yen"],
    "CN": ["china", "chinese", "beijing", "yuan", "renminbi", "cny"],
    "IN": ["india", "indian", "mumbai", "delhi", "rupee", "inr"],
    "FR": ["france", "french", "paris"],
    "AU": ["australia", "australian", "sydney", "aud"],
    "CA": ["canada", "canadian", "toronto", "cad"],
    "KR": ["korea", "korean", "seoul", "won"],
    "HK": ["hong kong", "hkex"],
    "SG": ["singapore"],
    "BR": ["brazil", "brazilian", "bovespa", "brl"],
    "MX": ["mexico", "mexican", "peso"],
    "EU": ["europe", "european", "eurozone", "ecb", "euro stoxx"],
    "SA": ["saudi", "riyadh", "opec"],
    "RU": ["russia", "russian", "ruble", "moscow"],
    "ZA": ["south africa", "rand", "johannesburg", "jse"],
    "TW": ["taiwan", "taiex", "twd"],
    "MY": ["malaysia", "klci", "ringgit"],
    "ID": ["indonesia", "jakarta", "rupiah"],
}

# Source credibility weights (0–1)
SOURCE_WEIGHTS: dict[str, float] = {
    "reuters":   1.0, "bloomberg":  1.0, "ft":        0.95,
    "wsj":       0.95, "cnbc":      0.85, "bbc":       0.85,
    "financial": 0.85, "economist": 0.90, "nikkei":    0.90,
    "moneycontrol": 0.75, "economic times": 0.75,
}


def _source_credibility(source: str) -> float:
    src = (source or "").lower()
    for key, weight in SOURCE_WEIGHTS.items():
        if key in src:
            return weight
    return 0.6  # default for unknown sources


def _sentiment(text: str) -> float:
    """Returns sentiment score in [-1, 1]."""
    tokens = re.findall(r"\b\w+\b", text.lower())
    score = 0.0
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        # Check for negation in the preceding 3 tokens
        window = tokens[max(0, i - 3): i]
        negated = any(w in NEGATIONS for w in window)
        intensified = any(w in INTENSIFIERS for w in window)
        multiplier = 1.5 if intensified else 1.0

        if tok in POS_WORDS:
            score += (-1.0 if negated else 1.0) * multiplier
        elif tok in NEG_WORDS:
            score += (1.0 if negated else -1.0) * multiplier
        i += 1

    # Normalise to [-1, 1] with a soft clip
    if score == 0:
        return 0.0
    return max(-1.0, min(1.0, score / max(abs(score), 3.0)))


def _extract_countries(text: str) -> list[str]:
    """Return ISO codes of all countries/entities mentioned in text."""
    low = text.lower()
    found: set[str] = set()

    # Company → country map
    for phrase, iso in COMPANY_COUNTRY.items():
        if phrase in low:
            found.add(iso)

    # Keyword → country map
    for iso, keywords in COUNTRY_KEYWORDS.items():
        for kw in keywords:
            if kw in low:
                found.add(iso)
                break

    return sorted(found)


def _extract_entities(text: str) -> list[dict[str, str]]:
    """Extract named entity mentions as [{name, type, country}]."""
    low = text.lower()
    entities = []
    seen: set[str] = set()
    for phrase, iso in COMPANY_COUNTRY.items():
        if phrase in low and phrase not in seen:
            entities.append({"name": phrase.title(), "type": "company", "country": iso})
            seen.add(phrase)
    return entities[:10]  # cap at 10 per article


def _impact_score(sentiment: float, source: str,
                  entity_count: int, current_volatility: float = 1.0) -> float:
    """
    Heuristic impact score in [-100, 100].
    Impact = sentiment × credibility × entity_relevance × 100
    Capped and rounded.
    """
    credibility = _source_credibility(source)
    relevance = min(1.0, 0.4 + 0.2 * entity_count)  # more entities = more relevant
    raw = sentiment * credibility * relevance * 100.0
    return round(max(-100.0, min(100.0, raw)), 2)


class NLPWorker:
    """
    Async worker that polls for unprocessed news_events and enriches them
    with entities, country codes, sentiment score, and impact score.
    """

    def __init__(self, db: Any, interval_seconds: int = 30) -> None:
        self._db = db
        self._interval = interval_seconds

    async def run(self, stop_event: asyncio.Event) -> None:
        logger.info("NLPWorker started (interval=%ds)", self._interval)
        while not stop_event.is_set():
            try:
                await self._process_batch()
            except Exception as exc:  # noqa: BLE001
                logger.error("NLPWorker batch error: %s", exc)
            await asyncio.sleep(self._interval)

    async def _process_batch(self) -> None:
        rows = await self._db.get_unprocessed_news(limit=50)
        if not rows:
            return

        processed = 0
        for row in rows:
            text = f"{row.get('headline', '')} {row.get('description', '') or ''}"
            source = row.get("source", "")

            sentiment = _sentiment(text)
            countries = _extract_countries(text)
            entities  = _extract_entities(text)
            impact    = _impact_score(sentiment, source, len(entities))

            await self._db.update_news_nlp(
                news_id=row["id"],
                sentiment=sentiment,
                impact=impact,
                entities=json.dumps(entities),
                country_codes=countries,
            )
            processed += 1

        if processed:
            logger.info("NLPWorker processed %d news articles", processed)
