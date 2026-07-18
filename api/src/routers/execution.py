"""
Execution router — gateway proxy for order execution and balances.
All routes require 'trader' role or higher.
"""
from __future__ import annotations

import os
import httpx
from typing import Any, Literal
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from auth import require_role

router = APIRouter()

EXECUTION_URL = os.getenv("EXECUTION_SERVICE_URL", "http://execution:8002")
_require_trader = require_role("trader")


class MarketOrderRequest(BaseModel):
    symbol: str = Field(..., example="BTC/USDT")
    side: Literal["buy", "sell"]
    amount: float = Field(..., gt=0)


class LimitOrderRequest(BaseModel):
    symbol: str = Field(..., example="BTC/USDT")
    side: Literal["buy", "sell"]
    amount: float = Field(..., gt=0)
    price: float = Field(..., gt=0)


@router.get("/balance", summary="Get account balances")
async def get_balance(
    request: Request,
    current_user: dict = Depends(_require_trader),
) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            auth_header = request.headers.get("Authorization", "")
            resp = await client.get(
                f"{EXECUTION_URL}/account/balance",
                headers={"Authorization": auth_header}
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as exc:
            raise HTTPException(status_code=exc.response.status_code, detail=exc.response.text)
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"Execution service unavailable: {exc}")


@router.post("/order/market", summary="Place a market order")
async def place_market_order(
    body: MarketOrderRequest,
    request: Request,
    current_user: dict = Depends(_require_trader),
) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=15) as client:
        try:
            auth_header = request.headers.get("Authorization", "")
            resp = await client.post(
                f"{EXECUTION_URL}/orders/market",
                json={
                    "symbol": body.symbol,
                    "side": body.side,
                    "amount": body.amount
                },
                headers={"Authorization": auth_header}
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as exc:
            raise HTTPException(status_code=exc.response.status_code, detail=exc.response.text)
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"Execution service unavailable: {exc}")


@router.post("/order/limit", summary="Place a limit order")
async def place_limit_order(
    body: LimitOrderRequest,
    request: Request,
    current_user: dict = Depends(_require_trader),
) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=15) as client:
        try:
            auth_header = request.headers.get("Authorization", "")
            resp = await client.post(
                f"{EXECUTION_URL}/orders/limit",
                json={
                    "symbol": body.symbol,
                    "side": body.side,
                    "amount": body.amount,
                    "price": body.price
                },
                headers={"Authorization": auth_header}
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as exc:
            raise HTTPException(status_code=exc.response.status_code, detail=exc.response.text)
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"Execution service unavailable: {exc}")


@router.get("/orders/open", summary="Get open orders")
async def open_orders(
    request: Request,
    symbol: str | None = None,
    current_user: dict = Depends(_require_trader),
) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            auth_header = request.headers.get("Authorization", "")
            params = {}
            if symbol:
                params["symbol"] = symbol
            resp = await client.get(
                f"{EXECUTION_URL}/orders/open",
                params=params,
                headers={"Authorization": auth_header}
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as exc:
            raise HTTPException(status_code=exc.response.status_code, detail=exc.response.text)
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"Execution service unavailable: {exc}")


@router.delete("/order/{order_id}", summary="Cancel order")
async def cancel_order(
    order_id: str,
    symbol: str,
    request: Request,
    current_user: dict = Depends(_require_trader),
) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            auth_header = request.headers.get("Authorization", "")
            resp = await client.delete(
                f"{EXECUTION_URL}/orders/{order_id}",
                params={"symbol": symbol},
                headers={"Authorization": auth_header}
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as exc:
            raise HTTPException(status_code=exc.response.status_code, detail=exc.response.text)
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"Execution service unavailable: {exc}")
