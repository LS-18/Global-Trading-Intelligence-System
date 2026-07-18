"""
Database writer — persists signal snapshots, OHLCV bars, and geo-intelligence
data (indices, commodities, news, NLP scores, participant flows) to TimescaleDB.
"""

from __future__ import annotations

import logging
from typing import Any

import asyncpg

logger = logging.getLogger(__name__)

# ── Existing tables ────────────────────────────────────────────────────────────

CREATE_SIGNALS_TABLE = """
CREATE TABLE IF NOT EXISTS signals (
    time          TIMESTAMPTZ       NOT NULL,
    symbol        TEXT              NOT NULL,
    price         DOUBLE PRECISION  NOT NULL,
    ema_short     DOUBLE PRECISION,
    ema_long      DOUBLE PRECISION,
    rsi           DOUBLE PRECISION,
    bb_upper      DOUBLE PRECISION,
    bb_middle     DOUBLE PRECISION,
    bb_lower      DOUBLE PRECISION,
    vwap          DOUBLE PRECISION,
    atr           DOUBLE PRECISION,
    macd_line     DOUBLE PRECISION,
    macd_signal   DOUBLE PRECISION,
    macd_hist     DOUBLE PRECISION,
    signal        TEXT              NOT NULL,
    confidence    DOUBLE PRECISION  NOT NULL
);
"""

CREATE_BARS_TABLE = """
CREATE TABLE IF NOT EXISTS bars (
    time        TIMESTAMPTZ       NOT NULL,
    symbol      TEXT              NOT NULL,
    open        DOUBLE PRECISION  NOT NULL,
    high        DOUBLE PRECISION  NOT NULL,
    low         DOUBLE PRECISION  NOT NULL,
    close       DOUBLE PRECISION  NOT NULL,
    volume      DOUBLE PRECISION  NOT NULL,
    source      TEXT
);
"""

HYPERTABLE_SIGNALS = "SELECT create_hypertable('signals', 'time', if_not_exists => TRUE);"
HYPERTABLE_BARS    = "SELECT create_hypertable('bars',    'time', if_not_exists => TRUE);"

CREATE_INDEX_SIGNALS = "CREATE INDEX IF NOT EXISTS idx_signals_symbol_time ON signals (symbol, time DESC);"
CREATE_INDEX_BARS    = "CREATE INDEX IF NOT EXISTS idx_bars_symbol_time    ON bars    (symbol, time DESC);"

# ── Geo-intelligence tables ────────────────────────────────────────────────────

CREATE_COUNTRIES_TABLE = """
CREATE TABLE IF NOT EXISTS countries (
    iso_code              TEXT PRIMARY KEY,
    name                  TEXT NOT NULL,
    region                TEXT,
    latitude              DOUBLE PRECISION,
    longitude             DOUBLE PRECISION,
    primary_index_ticker  TEXT
);
"""

CREATE_INDICES_TABLE = """
CREATE TABLE IF NOT EXISTS indices (
    ticker          TEXT PRIMARY KEY,
    country_iso     TEXT,
    name            TEXT NOT NULL,
    current_value   DOUBLE PRECISION,
    change_pct      DOUBLE PRECISION,
    last_updated    TIMESTAMPTZ
);
"""

CREATE_COMMODITIES_TABLE = """
CREATE TABLE IF NOT EXISTS commodities (
    ticker          TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    price           DOUBLE PRECISION,
    unit            TEXT,
    change_pct      DOUBLE PRECISION,
    last_updated    TIMESTAMPTZ
);
"""

CREATE_NEWS_EVENTS_TABLE = """
CREATE TABLE IF NOT EXISTS news_events (
    id              BIGSERIAL PRIMARY KEY,
    headline        TEXT NOT NULL,
    source          TEXT,
    published_at    TIMESTAMPTZ,
    raw_url         TEXT UNIQUE,
    description     TEXT,
    category        TEXT,
    sentiment_score DOUBLE PRECISION,
    impact_score    DOUBLE PRECISION,
    entities        JSONB,
    country_codes   TEXT[],
    processed       BOOLEAN DEFAULT FALSE
);
"""

CREATE_COUNTRY_IMPACT_TABLE = """
CREATE TABLE IF NOT EXISTS country_impact_scores (
    iso_code      TEXT    NOT NULL,
    window_hours  INTEGER NOT NULL,
    net_score     DOUBLE PRECISION DEFAULT 0,
    pos_score     DOUBLE PRECISION DEFAULT 0,
    neg_score     DOUBLE PRECISION DEFAULT 0,
    article_count INTEGER DEFAULT 0,
    updated_at    TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (iso_code, window_hours)
);
"""

CREATE_PARTICIPANT_FLOWS_TABLE = """
CREATE TABLE IF NOT EXISTS participant_flows (
    id          BIGSERIAL PRIMARY KEY,
    market_id   TEXT NOT NULL,
    category    TEXT NOT NULL,
    net_value   DOUBLE PRECISION,
    top_bought  JSONB,
    top_sold    JSONB,
    date        DATE NOT NULL,
    currency    TEXT DEFAULT 'INR',
    UNIQUE (market_id, category, date)
);
"""

CREATE_INDEX_NEWS         = "CREATE INDEX IF NOT EXISTS idx_news_published  ON news_events (published_at DESC);"
CREATE_INDEX_NEWS_COUNTRY = "CREATE INDEX IF NOT EXISTS idx_news_countries  ON news_events USING GIN (country_codes);"
CREATE_INDEX_IMPACT_UPD   = "CREATE INDEX IF NOT EXISTS idx_impact_updated  ON country_impact_scores (updated_at DESC);"

# ── Seed data: top-20 economies ────────────────────────────────────────────────

SEED_COUNTRIES = [
    ("US", "United States",  "Americas",     37.09,  -95.71, "^GSPC"),
    ("GB", "United Kingdom", "Europe",       55.38,   -3.44, "^FTSE"),
    ("DE", "Germany",        "Europe",       51.17,   10.45, "^GDAXI"),
    ("JP", "Japan",          "Asia",         36.20,  138.25, "^N225"),
    ("CN", "China",          "Asia",         35.86,  104.19, "000001.SS"),
    ("IN", "India",          "Asia",         20.59,   78.96, "^NSEI"),
    ("FR", "France",         "Europe",       46.23,    2.21, "^FCHI"),
    ("AU", "Australia",      "Oceania",     -25.27,  133.78, "^AXJO"),
    ("CA", "Canada",         "Americas",     56.13, -106.35, "^GSPTSE"),
    ("KR", "South Korea",    "Asia",         35.91,  127.77, "^KS11"),
    ("HK", "Hong Kong",      "Asia",         22.30,  114.17, "^HSI"),
    ("SG", "Singapore",      "Asia",          1.35,  103.82, "^STI"),
    ("BR", "Brazil",         "Americas",    -14.24,  -51.93, "^BVSP"),
    ("MX", "Mexico",         "Americas",     23.63, -102.55, "^MXX"),
    ("SA", "Saudi Arabia",   "Middle East",  23.89,   45.08, "TASI.SR"),
    ("ZA", "South Africa",   "Africa",      -30.56,   22.94, "^J203.JO"),
    ("RU", "Russia",         "Europe",       61.52,  105.32, "IMOEX.ME"),
    ("TW", "Taiwan",         "Asia",         23.70,  120.96, "^TWII"),
    ("MY", "Malaysia",       "Asia",          4.21,  101.98, "^KLSE"),
    ("ID", "Indonesia",      "Asia",         -0.79,  113.92, "^JKSE"),
]

SEED_INDICES = [
    ("^GSPC",     "US", "S&P 500"),
    ("^NDX",      "US", "Nasdaq 100"),
    ("^DJI",      "US", "Dow Jones Industrial"),
    ("^FTSE",     "GB", "FTSE 100"),
    ("^GDAXI",    "DE", "DAX"),
    ("^N225",     "JP", "Nikkei 225"),
    ("000001.SS", "CN", "Shanghai Composite"),
    ("^NSEI",     "IN", "Nifty 50"),
    ("^BSESN",    "IN", "BSE Sensex"),
    ("^FCHI",     "FR", "CAC 40"),
    ("^AXJO",     "AU", "ASX 200"),
    ("^GSPTSE",   "CA", "S&P/TSX Composite"),
    ("^KS11",     "KR", "KOSPI"),
    ("^HSI",      "HK", "Hang Seng Index"),
    ("^STI",      "SG", "Straits Times Index"),
    ("^BVSP",     "BR", "Bovespa"),
    ("^MXX",      "MX", "IPC Mexico"),
    ("TASI.SR",   "SA", "Tadawul All Share"),
    ("^J203.JO",  "ZA", "JSE All Share"),
    ("IMOEX.ME",  "RU", "MOEX Russia"),
    ("^TWII",     "TW", "TAIEX"),
    ("^KLSE",     "MY", "FTSE Bursa Malaysia KLCI"),
    ("^JKSE",     "ID", "IDX Composite"),
    ("^STOXX50E", "EU", "Euro Stoxx 50"),
]

SEED_COMMODITIES = [
    ("GC=F", "Gold",           "USD/oz"),
    ("SI=F", "Silver",         "USD/oz"),
    ("CL=F", "WTI Crude Oil",  "USD/bbl"),
    ("BZ=F", "Brent Crude Oil","USD/bbl"),
    ("NG=F", "Natural Gas",    "USD/MMBtu"),
    ("HG=F", "Copper",         "USD/lb"),
    ("ZW=F", "Wheat",          "USD/bu"),
    ("ZC=F", "Corn",           "USD/bu"),
    ("ZS=F", "Soybeans",       "USD/bu"),
    ("PL=F", "Platinum",       "USD/oz"),
]

# ── DML statements ─────────────────────────────────────────────────────────────

INSERT_SIGNAL = """
INSERT INTO signals (
    time, symbol, price, ema_short, ema_long, rsi,
    bb_upper, bb_middle, bb_lower, vwap, atr,
    macd_line, macd_signal, macd_hist, signal, confidence
) VALUES (
    to_timestamp($1::double precision / 1000), $2, $3, $4, $5, $6,
    $7, $8, $9, $10, $11, $12, $13, $14, $15, $16
);
"""

INSERT_BAR = """
INSERT INTO bars (time, symbol, open, high, low, close, volume, source)
VALUES (to_timestamp($1::double precision / 1000), $2, $3, $4, $5, $6, $7, $8)
ON CONFLICT DO NOTHING;
"""

UPSERT_INDEX = """
INSERT INTO indices (ticker, country_iso, name, current_value, change_pct, last_updated)
VALUES ($1, $2, $3, $4, $5, NOW())
ON CONFLICT (ticker) DO UPDATE SET
    current_value = EXCLUDED.current_value,
    change_pct    = EXCLUDED.change_pct,
    last_updated  = NOW();
"""

UPSERT_COMMODITY = """
INSERT INTO commodities (ticker, name, price, unit, change_pct, last_updated)
VALUES ($1, $2, $3, $4, $5, NOW())
ON CONFLICT (ticker) DO UPDATE SET
    price        = EXCLUDED.price,
    change_pct   = EXCLUDED.change_pct,
    last_updated = NOW();
"""

INSERT_NEWS_EVENT = """
INSERT INTO news_events (headline, source, published_at, raw_url, description, category)
VALUES ($1, $2, $3, $4, $5, $6)
ON CONFLICT (raw_url) DO NOTHING
RETURNING id;
"""

UPDATE_NEWS_NLP = """
UPDATE news_events
SET sentiment_score = $2,
    impact_score    = $3,
    entities        = $4::jsonb,
    country_codes   = $5,
    processed       = TRUE
WHERE id = $1;
"""

UPSERT_COUNTRY_IMPACT = """
INSERT INTO country_impact_scores
    (iso_code, window_hours, net_score, pos_score, neg_score, article_count, updated_at)
VALUES ($1, $2, $3, $4, $5, $6, NOW())
ON CONFLICT (iso_code, window_hours) DO UPDATE SET
    net_score     = EXCLUDED.net_score,
    pos_score     = EXCLUDED.pos_score,
    neg_score     = EXCLUDED.neg_score,
    article_count = EXCLUDED.article_count,
    updated_at    = NOW();
"""

UPSERT_PARTICIPANT_FLOW = """
INSERT INTO participant_flows
    (market_id, category, net_value, top_bought, top_sold, date, currency)
VALUES ($1, $2, $3, $4::jsonb, $5::jsonb, $6, $7)
ON CONFLICT (market_id, category, date) DO UPDATE SET
    net_value  = EXCLUDED.net_value,
    top_bought = EXCLUDED.top_bought,
    top_sold   = EXCLUDED.top_sold;
"""


class DatabaseWriter:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        self._pool = await asyncpg.create_pool(self._dsn, min_size=2, max_size=10)
        await self._migrate()
        logger.info("DatabaseWriter connected to TimescaleDB")

    async def close(self) -> None:
        if self._pool:
            await self._pool.close()

    async def _migrate(self) -> None:
        assert self._pool
        async with self._pool.acquire() as conn:
            # Existing signal/bar tables
            await conn.execute(CREATE_SIGNALS_TABLE)
            await conn.execute(CREATE_BARS_TABLE)
            await conn.execute(HYPERTABLE_SIGNALS)
            await conn.execute(HYPERTABLE_BARS)
            await conn.execute(CREATE_INDEX_SIGNALS)
            await conn.execute(CREATE_INDEX_BARS)
            # New geo-intelligence tables
            await conn.execute(CREATE_COUNTRIES_TABLE)
            await conn.execute(CREATE_INDICES_TABLE)
            await conn.execute(CREATE_COMMODITIES_TABLE)
            await conn.execute(CREATE_NEWS_EVENTS_TABLE)
            await conn.execute(CREATE_COUNTRY_IMPACT_TABLE)
            await conn.execute(CREATE_PARTICIPANT_FLOWS_TABLE)
            await conn.execute(CREATE_INDEX_NEWS)
            await conn.execute(CREATE_INDEX_NEWS_COUNTRY)
            await conn.execute(CREATE_INDEX_IMPACT_UPD)
            # Seed if empty
            count = await conn.fetchval("SELECT COUNT(*) FROM countries")
            if count == 0:
                await self._seed(conn)
        logger.info("TimescaleDB schema ready")

    async def _seed(self, conn: asyncpg.Connection) -> None:
        for row in SEED_COUNTRIES:
            await conn.execute(
                "INSERT INTO countries (iso_code,name,region,latitude,longitude,primary_index_ticker)"
                " VALUES ($1,$2,$3,$4,$5,$6) ON CONFLICT DO NOTHING",
                *row,
            )
        for row in SEED_INDICES:
            await conn.execute(
                "INSERT INTO indices (ticker,country_iso,name,current_value,change_pct,last_updated)"
                " VALUES ($1,$2,$3,NULL,NULL,NULL) ON CONFLICT DO NOTHING",
                *row,
            )
        for row in SEED_COMMODITIES:
            await conn.execute(
                "INSERT INTO commodities (ticker,name,price,unit,change_pct,last_updated)"
                " VALUES ($1,$2,NULL,$3,NULL,NULL) ON CONFLICT DO NOTHING",
                *row,
            )
        logger.info("Seeded %d countries, %d indices, %d commodities",
                    len(SEED_COUNTRIES), len(SEED_INDICES), len(SEED_COMMODITIES))

    # ── Existing writers ───────────────────────────────────────────────────────

    async def write_signal(self, snapshot: dict[str, Any]) -> None:
        assert self._pool

        def _f(key: str) -> float | None:
            v = snapshot.get(key)
            try:
                return float(v) if v is not None and str(v) != "None" else None
            except (TypeError, ValueError):
                return None

        async with self._pool.acquire() as conn:
            await conn.execute(
                INSERT_SIGNAL,
                int(snapshot["timestamp_ms"]),
                snapshot["symbol"],
                float(snapshot["price"]),
                _f("ema_short"), _f("ema_long"), _f("rsi"),
                _f("bb_upper"), _f("bb_middle"), _f("bb_lower"),
                _f("vwap"), _f("atr"),
                _f("macd_line"), _f("macd_signal"), _f("macd_hist"),
                snapshot["signal"],
                float(snapshot["confidence"]),
            )

    async def write_bar(self, bar: dict[str, Any]) -> None:
        assert self._pool
        async with self._pool.acquire() as conn:
            await conn.execute(
                INSERT_BAR,
                int(bar["open_time_ms"]),
                bar["symbol"],
                float(bar["open"]),  float(bar["high"]),
                float(bar["low"]),   float(bar["close"]),
                float(bar["volume"]),bar.get("source", "unknown"),
            )

    # ── New geo writers ────────────────────────────────────────────────────────

    async def upsert_index(self, ticker: str, country_iso: str, name: str,
                           value: float, change_pct: float) -> None:
        assert self._pool
        async with self._pool.acquire() as conn:
            await conn.execute(UPSERT_INDEX, ticker, country_iso, name, value, change_pct)

    async def upsert_commodity(self, ticker: str, name: str, price: float,
                               unit: str, change_pct: float) -> None:
        assert self._pool
        async with self._pool.acquire() as conn:
            await conn.execute(UPSERT_COMMODITY, ticker, name, price, unit, change_pct)

    async def insert_news_event(self, headline: str, source: str, published_at: Any,
                                raw_url: str, description: str, category: str) -> int | None:
        assert self._pool
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(INSERT_NEWS_EVENT,
                                      headline, source, published_at,
                                      raw_url, description, category)
            return row["id"] if row else None

    async def update_news_nlp(self, news_id: int, sentiment: float, impact: float,
                              entities: str, country_codes: list[str]) -> None:
        assert self._pool
        async with self._pool.acquire() as conn:
            await conn.execute(UPDATE_NEWS_NLP, news_id, sentiment, impact,
                               entities, country_codes)

    async def upsert_country_impact(self, iso_code: str, window_hours: int,
                                    net_score: float, pos_score: float,
                                    neg_score: float, article_count: int) -> None:
        assert self._pool
        async with self._pool.acquire() as conn:
            await conn.execute(UPSERT_COUNTRY_IMPACT,
                               iso_code, window_hours,
                               net_score, pos_score, neg_score, article_count)

    async def upsert_participant_flow(self, market_id: str, category: str,
                                      net_value: float, top_bought: str,
                                      top_sold: str, date: Any,
                                      currency: str = "INR") -> None:
        assert self._pool
        async with self._pool.acquire() as conn:
            await conn.execute(UPSERT_PARTICIPANT_FLOW,
                               market_id, category, net_value,
                               top_bought, top_sold, date, currency)

    async def get_unprocessed_news(self, limit: int = 50) -> list[dict[str, Any]]:
        assert self._pool
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT id, headline, description, source, category "
                "FROM news_events WHERE processed = FALSE "
                "ORDER BY published_at DESC LIMIT $1",
                limit,
            )
        return [dict(r) for r in rows]

    async def get_news_for_impact(self, window_hours: int,
                                  limit: int = 500) -> list[dict[str, Any]]:
        assert self._pool
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT id, country_codes, sentiment_score, impact_score, source "
                "FROM news_events WHERE processed = TRUE "
                "  AND published_at >= NOW() - ($1 || ' hours')::INTERVAL "
                "ORDER BY published_at DESC LIMIT $2",
                str(window_hours), limit,
            )
        return [dict(r) for r in rows]
