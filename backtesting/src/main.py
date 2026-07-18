"""
Backtesting Service — FastAPI
Runs backtests on demand and returns full performance metrics + trade log.
"""

import logging
import os
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from dataclasses import asdict

from engine import BacktestEngine
from data_loader import load_from_db, load_from_binance

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("backtesting")

app = FastAPI(
    title="Trading Intelligence Backtester",
    version="1.0.0",
    description="Replay historical bars through the signal engine and measure performance.",
)

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

raw_dsn = os.getenv("TIMESCALEDB_DSN", "")
DB_DSN = raw_dsn
if raw_dsn.startswith("postgresql://"):
    body = raw_dsn[len("postgresql://"):]
    if "@" in body:
        auth_part, host_part = body.rsplit("@", 1)
        if ":" in auth_part:
            user, password = auth_part.split(":", 1)
            import urllib.parse
            encoded_password = urllib.parse.quote_plus(password)
            DB_DSN = f"postgresql://{user}:{encoded_password}@{host_part}"



# ── Request schema ────────────────────────────────────────────────────────────

class BacktestRequest(BaseModel):
    symbol: str = Field("BTCUSDT", example="BTCUSDT")
    interval: str = Field("1h", example="1h")
    limit: int = Field(500, ge=50, le=1000)
    initial_capital: float = Field(10_000.0, gt=0)
    risk_per_trade_pct: float = Field(1.0, gt=0, le=10)
    atr_stop_multiplier: float = Field(2.0, gt=0)
    take_profit_multiplier: float = Field(3.0, gt=0)
    confidence_threshold: float = Field(0.5, ge=0.1, le=1.0)
    ema_short: int = Field(9, ge=2)
    ema_long: int = Field(21, ge=5)
    rsi_period: int = Field(14, ge=2)
    # Optional: load from DB instead of Binance
    start_ms: int | None = None
    end_ms: int | None = None
    use_db: bool = False


# ── Routes ────────────────────────────────────────────────────────────────────

@app.post("/backtest", summary="Run a backtest")
async def run_backtest(req: BacktestRequest):
    logger.info("Backtest requested: %s %s limit=%d", req.symbol, req.interval, req.limit)

    # Load data
    try:
        if req.use_db and DB_DSN and req.start_ms and req.end_ms:
            bars = await load_from_db(DB_DSN, req.symbol, req.start_ms, req.end_ms)
        else:
            bars = await load_from_binance(req.symbol, req.interval, req.limit)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Data load failed: {exc}") from exc

    if len(bars) < 50:
        raise HTTPException(status_code=400, detail="Insufficient data — need at least 50 bars")

    # Run engine
    engine = BacktestEngine(
        symbol=req.symbol,
        initial_capital=req.initial_capital,
        risk_per_trade_pct=req.risk_per_trade_pct,
        atr_stop_multiplier=req.atr_stop_multiplier,
        take_profit_multiplier=req.take_profit_multiplier,
        confidence_threshold=req.confidence_threshold,
        ema_short=req.ema_short,
        ema_long=req.ema_long,
        rsi_period=req.rsi_period,
    )
    result = engine.run(bars)
    logger.info(
        "Backtest complete: %d trades, win_rate=%.1f%%, pnl=%.2f, sharpe=%.2f",
        result.total_trades, result.win_rate, result.total_pnl, result.sharpe_ratio,
    )
    return asdict(result)


@app.get("/health")
async def health():
    return {"status": "ok"}
