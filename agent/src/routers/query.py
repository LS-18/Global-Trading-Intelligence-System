"""
Query router — receives a user question, builds a context-enriched prompt
with conversation history, calls the LLM, and stores the exchange in Redis.
"""

from __future__ import annotations

import os
import logging
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

from llm import LLMClient
from memory import ConversationMemory

logger = logging.getLogger(__name__)
router = APIRouter()

_llm: LLMClient | None = None


def get_llm() -> LLMClient:
    global _llm
    if _llm is None:
        _llm = LLMClient(
            provider=os.getenv("LLM_PROVIDER", "openai"),
            model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
            api_key=os.getenv("LLM_API_KEY", ""),
            base_url=os.getenv("LLM_BASE_URL"),
        )
    return _llm


class QueryRequest(BaseModel):
    question: str
    symbols: list[str] = []
    session_id: str = "default"


class QueryResponse(BaseModel):
    answer: str
    sources: list[str] = []
    session_id: str = "default"


class ClearRequest(BaseModel):
    session_id: str = "default"


async def _get_accuracy_metrics(pool) -> str:
    if not pool:
        return "No database connection available to audit prediction accuracy."
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch("""
                WITH signal_outcomes AS (
                    SELECT 
                        s.time AS signal_time,
                        s.symbol,
                        s.price AS entry_price,
                        s.signal AS signal_type,
                        (SELECT b.close FROM bars b 
                         WHERE b.symbol = s.symbol 
                           AND b.time > s.time 
                         ORDER BY b.time ASC 
                         LIMIT 1) AS exit_price
                    FROM signals s
                    WHERE s.signal IN ('BUY', 'SELL')
                      AND s.time >= NOW() - INTERVAL '7 days'
                )
                SELECT 
                    symbol,
                    signal_type,
                    COUNT(*) AS total_signals,
                    SUM(CASE 
                        WHEN signal_type = 'BUY' AND exit_price > entry_price THEN 1
                        WHEN signal_type = 'SELL' AND exit_price < entry_price THEN 1
                        ELSE 0
                    END) AS correct_signals
                FROM signal_outcomes
                WHERE exit_price IS NOT NULL
                GROUP BY symbol, signal_type;
            """)
            if not rows:
                return "Not enough historical validation records to evaluate prediction accuracy yet."
            
            lines = ["Here is the system's verified signal prediction accuracy scorecard (evaluated over the last 7 days):"]
            for r in rows:
                sym = r["symbol"]
                sig = r["signal_type"]
                total = r["total_signals"]
                correct = r["correct_signals"]
                accuracy = (correct / total) * 100 if total > 0 else 0
                lines.append(f"  - {sym} {sig} signals: {correct}/{total} correct ({accuracy:.1f}% accuracy)")
            return "\n".join(lines)
    except Exception as e:
        return f"Error loading accuracy scorecard: {e}"


def _build_system_prompt(signals: list[dict[str, Any]], accuracy_metrics: str) -> str:
    lines = [
        "You are a professional trading intelligence assistant with memory of this conversation.",
        "You have access to the following live market signals:\n",
    ]
    if signals:
        for s in signals:
            symbol   = s.get("symbol", "?")
            price    = s.get("price", "?")
            signal   = s.get("signal", "?")
            rsi      = s.get("rsi", "?")
            ema_s    = s.get("ema_short", "?")
            ema_l    = s.get("ema_long", "?")
            atr      = s.get("atr", "?")
            macd     = s.get("macd_line", "?")
            conf     = s.get("confidence", "?")
            lines.append(
                f"  {symbol}: price={price}, signal={signal}, RSI={rsi}, "
                f"EMA_short={ema_s}, EMA_long={ema_l}, ATR={atr}, MACD={macd}, confidence={conf}"
            )
    else:
        lines.append("  No live signal data available at this time.")

    lines += [
        "",
        "Self-Learning Performance Scorecard:",
        accuracy_metrics,
        "",
        "Rules:",
        "- Answer based on this data and your trading knowledge.",
        "- Reference prior conversation turns when relevant.",
        "- Be concise and accurate.",
        "- Never give direct financial advice ('you should buy/sell').",
        "- Acknowledge missing data honestly.",
        "- Use the self-learning scorecard to critique your own predictions, highlight which symbols are most reliable, and warn the user about any underperforming signal channels.",
    ]
    return "\n".join(lines)


@router.post("/query", response_model=QueryResponse)
async def query(body: QueryRequest, request: Request) -> QueryResponse:
    redis_client = request.app.state.redis
    memory = ConversationMemory(redis_client.redis)
    db_pool = getattr(request.app.state, "db_pool", None)

    # Fetch signals, chat history, and accuracy audit in parallel
    signals, history, accuracy_metrics = await _gather(
        redis_client.get_all_signals(),
        memory.get_history(body.session_id),
        _get_accuracy_metrics(db_pool),
    )

    system_prompt = _build_system_prompt(signals, accuracy_metrics)
    llm = get_llm()

    # Build message list: system + history + new user turn
    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(history)
    messages.append({"role": "user", "content": body.question})

    answer = await llm.complete_messages(messages)

    # Persist the new turn
    await memory.add_turn(body.session_id, body.question, answer)

    return QueryResponse(
        answer=answer,
        session_id=body.session_id,
    )


@router.post("/clear", summary="Clear conversation history for a session")
async def clear_memory(body: ClearRequest, request: Request) -> dict:
    redis_client = request.app.state.redis
    memory = ConversationMemory(redis_client.redis)
    await memory.clear(body.session_id)
    return {"detail": f"Memory cleared for session '{body.session_id}'"}


@router.get("/sessions", summary="List active session IDs")
async def list_sessions(request: Request) -> list[str]:
    redis_client = request.app.state.redis
    memory = ConversationMemory(redis_client.redis)
    return await memory.list_sessions()


@router.get("/history/{session_id}", response_model=list[dict[str, str]], summary="Get conversation history for a session")
async def get_history(session_id: str, request: Request) -> list[dict[str, str]]:
    redis_client = request.app.state.redis
    memory = ConversationMemory(redis_client.redis)
    return await memory.get_history(session_id)


async def _gather(*coros):
    import asyncio
    return await asyncio.gather(*coros)
