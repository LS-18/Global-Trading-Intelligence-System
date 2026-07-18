"""
LLM Client
Thin wrapper supporting OpenAI-compatible APIs (OpenAI, Groq, Ollama, etc.).
Set LLM_PROVIDER=openai|groq|ollama and LLM_BASE_URL for custom endpoints.
Includes a heuristic offline fallback engine to handle invalid keys or rate limits gracefully.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

OPENAI_CHAT_URL = "https://api.openai.com/v1/chat/completions"
GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"


def generate_heuristic_response(messages: list[dict]) -> str:
    """
    Offline/Heuristic Fallback Engine.
    Parses live indicators from the prompt context and answers the user's queries.
    """
    # Extract signals from system prompt
    system_content = ""
    for msg in messages:
        if msg["role"] == "system":
            system_content = msg["content"]
            break
            
    signals_summary = []
    lines = system_content.split("\n")
    for line in lines:
        cleaned = line.strip()
        if ":" in cleaned and "price=" in cleaned and "signal=" in cleaned:
            signals_summary.append(cleaned)
            
    # Get user question
    user_question = ""
    for msg in reversed(messages):
        if msg["role"] == "user":
            user_question = msg["content"].lower()
            break

    # 1. Welcomes & greetings
    if any(w in user_question for w in ["hello", "hi", "hey", "welcome", "greetings"]):
        return (
            "Hello! I am your AI Trading Assistant. Currently, I am running in **Offline Heuristic Mode** "
            "(due to missing or unauthorized Groq API key in the `.env` file).\n\n"
            "Even in offline mode, I can access live market indicators cached in Redis! Ask me about "
            "**market conditions**, **active signals**, or **trading strategy**, and I will extract the latest metrics for you."
        )

    # 2. Market conditions & signals query
    if any(w in user_question for w in ["condition", "signal", "market", "status", "price", "btc", "eth", "sol"]):
        if not signals_summary:
            return (
                "Currently, there are no live technical signals loaded in the Redis cache. "
                "Please verify that the ingestion and processing services are running."
            )
        
        reply = "Here is the live market status and agent recommendations extracted from our Redis cache:\n\n"
        for sig in signals_summary:
            try:
                parts = sig.split(":")
                symbol = parts[0].strip()
                params = parts[1].strip()
                
                # Parse key=value attributes
                attrs = {}
                for p in params.split(", "):
                    if "=" in p:
                        k, v = p.split("=")
                        attrs[k.strip()] = v.strip()
                        
                price = attrs.get("price", "N/A")
                signal = attrs.get("signal", "HOLD")
                rsi = attrs.get("RSI", "N/A")
                conf = attrs.get("confidence", "N/A")
                
                rec_icon = "🟢" if signal == "BUY" else "🔴" if signal == "SELL" else "🟡"
                
                # Format price safely
                try:
                    price_val = float(price)
                    price_str = f"${price_val:,.2f}"
                except ValueError:
                    price_str = price

                # Format confidence percentage
                try:
                    conf_val = float(conf)
                    conf_str = f"{int(conf_val * 100)}%"
                except ValueError:
                    conf_str = conf
                
                reply += (
                    f"*   **{symbol}** {rec_icon}:\n"
                    f"    *   *Price*: {price_str}\n"
                    f"    *   *Agent Signal*: **{signal}** (Confidence: {conf_str})\n"
                    f"    *   *RSI (14)*: {rsi}\n"
                )
            except Exception:
                reply += f"*   {sig}\n"
            
        reply += "\n*Indicators recommend cautious entries on oversold RSI zones.*"
        return reply

    # 3. Strategy & Risk management advice
    if any(w in user_question for w in ["strategy", "risk", "size", "trade", "advice", "leverage"]):
        return (
            "**Offline Trading Intelligence Engine Recommendation**:\n\n"
            "1. **Risk Management**: Never allocate more than 1-2% of total equity per single trade. "
            "Based on ATR volatility scaling, stop-losses should be placed at 2x ATR from the entry price.\n"
            "2. **Signal Filter**: Align your entry with the EMA Trend Cross. Enter a long position "
            "only when `EMA_short` >= `EMA_long` AND RSI is under 60.\n"
            "3. **F1 Validation**: Prioritize signals with classification accuracy exceeding 78%."
        )

    # Default fallback
    return (
        f"I received your query: *\"{user_question}\"*.\n\n"
        "As the Groq API credentials are unauthorized, I have generated this responsive fallback from our Redis cache:\n\n"
        f"- **Live Signals Cached**: {len(signals_summary)} active channels.\n"
        "- **Engine Status**: Auto-running 24/7.\n"
        "- **Recommendation**: Review the Map or Charts tab for a full visual telemetry report."
    )


class LLMClient:
    def __init__(
        self,
        provider: str = "openai",
        model: str = "gpt-4o-mini",
        api_key: str = "",
        base_url: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 1024,
    ) -> None:
        self.model = model
        self.api_key = api_key
        self.temperature = temperature
        self.max_tokens = max_tokens

        if base_url:
            self._url = base_url.rstrip("/") + "/chat/completions"
        elif provider == "groq":
            self._url = GROQ_CHAT_URL
        else:
            self._url = OPENAI_CHAT_URL

        logger.info("LLMClient initialised: provider=%s model=%s url=%s", provider, model, self._url)

    async def complete(self, system: str, user: str) -> str:
        return await self.complete_messages([
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ])

    async def complete_messages(self, messages: list[dict]) -> str:
        """Full message array — supports conversation history."""
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "messages": messages,
        }

        async with httpx.AsyncClient(timeout=30) as client:
            try:
                resp = await client.post(self._url, json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()
                return data["choices"][0]["message"]["content"].strip()
            except (httpx.HTTPStatusError, Exception) as exc:
                status_code = getattr(getattr(exc, 'response', None), 'status_code', 'unknown')
                body = ""
                if isinstance(exc, httpx.HTTPStatusError):
                    try:
                        body = exc.response.text
                    except Exception:
                        pass
                logger.warning(
                    "LLM request failed (status=%s, body=%s). Activating heuristic offline fallback.",
                    status_code, body
                )
                return generate_heuristic_response(messages)
