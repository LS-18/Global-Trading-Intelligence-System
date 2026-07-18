import React from "react";
import type { SignalSnapshot } from "../types";

interface Props {
  signal: SignalSnapshot;
}

const SIGNAL_COLORS: Record<string, string> = {
  BUY: "#22c55e",
  SELL: "#ef4444",
  HOLD: "#f59e0b",
  NO_DATA: "#6b7280",
};

export const SignalCard: React.FC<Props> = ({ signal }) => {
  const color = SIGNAL_COLORS[signal.signal] ?? "#6b7280";
  const confidence = signal.confidence ? (parseFloat(signal.confidence) * 100).toFixed(1) : "—";
  const price = signal.price ? parseFloat(signal.price).toLocaleString(undefined, { minimumFractionDigits: 2 }) : "—";
  const rsi = signal.rsi ? parseFloat(signal.rsi).toFixed(2) : "—";
  const emaShort = signal.ema_short ? parseFloat(signal.ema_short).toFixed(4) : "—";
  const emaLong = signal.ema_long ? parseFloat(signal.ema_long).toFixed(4) : "—";

  return (
    <div
      style={{
        border: `2px solid ${color}`,
        borderRadius: 12,
        padding: "16px 20px",
        background: "#1e2130",
        minWidth: 220,
        flex: "1 1 220px",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <span style={{ fontWeight: 700, fontSize: 18 }}>{signal.symbol}</span>
        <span
          style={{
            background: color,
            color: "#000",
            borderRadius: 6,
            padding: "2px 10px",
            fontWeight: 700,
            fontSize: 13,
          }}
        >
          {signal.signal}
        </span>
      </div>
      <div style={{ marginTop: 12, fontSize: 24, fontWeight: 700 }}>${price}</div>
      <div style={{ marginTop: 12, fontSize: 13, color: "#94a3b8", display: "grid", gridTemplateColumns: "1fr 1fr", gap: "4px 16px" }}>
        <span>RSI</span><span style={{ color: "#e2e8f0" }}>{rsi}</span>
        <span>EMA {signal.ema_short ? "short" : "—"}</span><span style={{ color: "#e2e8f0" }}>{emaShort}</span>
        <span>EMA long</span><span style={{ color: "#e2e8f0" }}>{emaLong}</span>
        <span>Confidence</span><span style={{ color: color }}>{confidence}%</span>
      </div>
    </div>
  );
};
