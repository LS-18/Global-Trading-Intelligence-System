/**
 * TradePanel
 * Glassmorphic Spot Order Placement panel.
 * Integrates with API execution proxy router to submit market/limit orders and display spot balances.
 */
import React, { useState, useEffect, useCallback } from "react";
import { apiFetch } from "../hooks/useApi";

interface TradePanelProps {
  symbol: string; // e.g. "BTCUSDT"
}

export const TradePanel: React.FC<TradePanelProps> = ({ symbol }) => {
  const [orderType, setOrderType] = useState<"market" | "limit">("market");
  const [amount, setAmount] = useState<string>("");
  const [price, setPrice] = useState<string>("");
  const [balances, setBalances] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState<boolean>(false);
  const [message, setMessage] = useState<{ text: string; type: "success" | "error" } | null>(null);

  // Normalize symbol from BTCUSDT -> BTC/USDT
  const normalizedSymbol = symbol.replace("USDT", "/USDT");
  const baseAsset = symbol.replace("USDT", ""); // e.g. BTC

  const fetchBalances = useCallback(async () => {
    try {
      const res = await apiFetch("/api/v1/execution/balance");
      if (res.ok) {
        setBalances(await res.json());
      }
    } catch (e) {
      // ignore
    }
  }, []);

  useEffect(() => {
    fetchBalances();
    const interval = setInterval(fetchBalances, 5000);
    return () => clearInterval(interval);
  }, [fetchBalances, symbol]);

  const handleTrade = async (side: "buy" | "sell") => {
    const qty = parseFloat(amount);
    if (isNaN(qty) || qty <= 0) {
      setMessage({ text: "Please enter a valid amount", type: "error" });
      return;
    }

    setLoading(true);
    setMessage(null);

    try {
      let res;
      if (orderType === "market") {
        res = await apiFetch("/api/v1/execution/order/market", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            symbol: normalizedSymbol,
            side,
            amount: qty
          }),
        });
      } else {
        const lmtPrice = parseFloat(price);
        if (isNaN(lmtPrice) || lmtPrice <= 0) {
          setMessage({ text: "Please enter a valid limit price", type: "error" });
          setLoading(false);
          return;
        }
        res = await apiFetch("/api/v1/execution/order/limit", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            symbol: normalizedSymbol,
            side,
            amount: qty,
            price: lmtPrice
          }),
        });
      }

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Order placement failed");
      }

      setMessage({
        text: `ORDER FILLED: ${side.toUpperCase()} ${qty} ${baseAsset} successfully placed.`,
        type: "success"
      });
      setAmount("");
      setPrice("");
      fetchBalances();
    } catch (err: any) {
      setMessage({ text: err.message || "Order failed", type: "error" });
    } finally {
      setLoading(false);
    }
  };

  const usdtBalance = balances["USDT"] || 0;
  const assetBalance = balances[baseAsset] || 0;

  return (
    <div style={{
      background: "rgba(23, 29, 34, 0.6)",
      backdropFilter: "blur(12px)",
      border: "1px solid rgba(255, 255, 255, 0.05)",
      borderRadius: 12,
      padding: 16,
      display: "flex",
      flexDirection: "column",
      gap: 12,
    }}>
      <div style={{ borderBottom: "1px solid rgba(255,255,255,0.06)", paddingBottom: 6 }}>
        <h4 style={{ fontSize: 11, fontWeight: 800, color: "#fb923c", margin: 0, textTransform: "uppercase", letterSpacing: "0.5px" }}>
          Spot Execution Terminal
        </h4>
        <span style={{ fontSize: 9, color: "#64748b" }}>Place manual spot orders on {normalizedSymbol}</span>
      </div>

      {/* Balances */}
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10, color: "#94a3b8", background: "rgba(0,0,0,0.15)", padding: "6px 10px", borderRadius: 6 }}>
        <div>
          <span>USDT: </span>
          <strong style={{ color: "#f8fafc", fontFamily: "monospace" }}>${usdtBalance.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</strong>
        </div>
        <div>
          <span>{baseAsset}: </span>
          <strong style={{ color: "#f8fafc", fontFamily: "monospace" }}>{assetBalance.toFixed(4)}</strong>
        </div>
      </div>

      {/* Order Type Toggle */}
      <div style={{ display: "flex", background: "rgba(0,0,0,0.2)", borderRadius: 8, padding: 2 }}>
        <button
          onClick={() => setOrderType("market")}
          style={{
            flex: 1,
            background: orderType === "market" ? "rgba(255, 255, 255, 0.05)" : "transparent",
            border: "none",
            borderRadius: 6,
            color: orderType === "market" ? "#fb923c" : "#64748b",
            fontSize: 10,
            fontWeight: 700,
            padding: "5px 0",
            cursor: "pointer",
            transition: "all 0.15s ease"
          }}
        >
          MARKET
        </button>
        <button
          onClick={() => setOrderType("limit")}
          style={{
            flex: 1,
            background: orderType === "limit" ? "rgba(255, 255, 255, 0.05)" : "transparent",
            border: "none",
            borderRadius: 6,
            color: orderType === "limit" ? "#fb923c" : "#64748b",
            fontSize: 10,
            fontWeight: 700,
            padding: "5px 0",
            cursor: "pointer",
            transition: "all 0.15s ease"
          }}
        >
          LIMIT
        </button>
      </div>

      {/* Form Fields */}
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
          <label style={{ fontSize: 9, color: "#64748b", fontWeight: 700 }}>Amount ({baseAsset})</label>
          <input
            type="number"
            step="any"
            placeholder="0.00"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            style={{
              background: "rgba(15, 23, 42, 0.6)",
              border: "1px solid rgba(255,255,255,0.06)",
              borderRadius: 6,
              color: "#f8fafc",
              padding: "6px 10px",
              fontSize: 11,
              fontFamily: "monospace",
              outline: "none"
            }}
          />
        </div>

        {orderType === "limit" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
            <label style={{ fontSize: 9, color: "#64748b", fontWeight: 700 }}>Limit Price (USDT)</label>
            <input
              type="number"
              step="any"
              placeholder="Price"
              value={price}
              onChange={(e) => setPrice(e.target.value)}
              style={{
                background: "rgba(15, 23, 42, 0.6)",
                border: "1px solid rgba(255,255,255,0.06)",
                borderRadius: 6,
                color: "#f8fafc",
                padding: "6px 10px",
                fontSize: 11,
                fontFamily: "monospace",
                outline: "none"
              }}
            />
          </div>
        )}
      </div>

      {/* Buttons */}
      <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
        <button
          onClick={() => handleTrade("buy")}
          disabled={loading}
          style={{
            flex: 1,
            background: "#26a69a",
            color: "#fff",
            border: "none",
            borderRadius: 6,
            padding: "8px 0",
            fontSize: 11,
            fontWeight: 800,
            cursor: "pointer",
            opacity: loading ? 0.6 : 1,
            transition: "all 0.15s ease",
            boxShadow: "0 2px 6px rgba(38, 166, 154, 0.15)"
          }}
          onMouseEnter={(e) => { if(!loading) e.currentTarget.style.filter = "brightness(1.15)"; }}
          onMouseLeave={(e) => { if(!loading) e.currentTarget.style.filter = "none"; }}
        >
          BUY / LONG
        </button>
        <button
          onClick={() => handleTrade("sell")}
          disabled={loading}
          style={{
            flex: 1,
            background: "#ef5350",
            color: "#fff",
            border: "none",
            borderRadius: 6,
            padding: "8px 0",
            fontSize: 11,
            fontWeight: 800,
            cursor: "pointer",
            opacity: loading ? 0.6 : 1,
            transition: "all 0.15s ease",
            boxShadow: "0 2px 6px rgba(239, 83, 80, 0.15)"
          }}
          onMouseEnter={(e) => { if(!loading) e.currentTarget.style.filter = "brightness(1.15)"; }}
          onMouseLeave={(e) => { if(!loading) e.currentTarget.style.filter = "none"; }}
        >
          SELL / SHORT
        </button>
      </div>

      {/* Feedback Message */}
      {message && (
        <div style={{
          fontSize: 9.5,
          color: message.type === "success" ? "#26a69a" : "#ef5350",
          background: message.type === "success" ? "rgba(38, 166, 154, 0.05)" : "rgba(239, 83, 80, 0.05)",
          border: `1px solid ${message.type === "success" ? "rgba(38, 166, 154, 0.15)" : "rgba(239, 83, 80, 0.15)"}`,
          padding: "6px 8px",
          borderRadius: 6,
          textAlign: "center",
          fontWeight: 500,
        }}>
          {message.text}
        </div>
      )}
    </div>
  );
};
