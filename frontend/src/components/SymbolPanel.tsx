/**
 * SymbolPanel — shows all charts for one trading symbol.
 * Uses useSignalHistory to load historical data from TimescaleDB via the API.
 */
import React, { useState, useMemo } from "react";
import { useSignalHistory, useBarHistory } from "../hooks/useHistory";
import { PriceChart } from "./PriceChart";

interface Props {
  symbol: string;
}

const WINDOWS = [
  { label: "30m", minutes: 30 },
  { label: "1h", minutes: 60 },
  { label: "4h", minutes: 240 },
  { label: "1d", minutes: 1440 },
];

export const SymbolPanel: React.FC<Props> = ({ symbol }) => {
  const [window, setWindow] = useState(60);
  const { data: signals, loading: signalsLoading, error } = useSignalHistory(symbol, window);
  const { data: bars, loading: barsLoading } = useBarHistory(symbol, window);

  const mergedData = useMemo(() => {
    const barMap = new Map<number, any>();
    bars.forEach((b) => barMap.set(b.timestamp_ms, b));

    return signals.map((s) => {
      const b = barMap.get(s.timestamp_ms);
      return {
        ...s,
        open: b ? b.open : s.price,
        high: b ? b.high : s.price,
        low: b ? b.low : s.price,
        close: b ? b.close : s.price,
      };
    });
  }, [signals, bars]);

  const loading = signalsLoading || barsLoading;

  return (
    <div style={{ marginBottom: 24 }}>
      {/* Panel header */}
      <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 8 }}>
        <span style={{ fontWeight: 700, fontSize: 16 }}>{symbol}</span>
        <div style={{ display: "flex", gap: 4 }}>
          {WINDOWS.map((w) => (
            <button
              key={w.minutes}
              onClick={() => setWindow(w.minutes)}
              aria-pressed={window === w.minutes}
              style={{
                background: window === w.minutes ? "#3b4cca" : "#2d3148",
                border: "none",
                borderRadius: 6,
                padding: "3px 10px",
                color: window === w.minutes ? "#fff" : "#94a3b8",
                cursor: "pointer",
                fontSize: 12,
                fontWeight: 600,
              }}
            >
              {w.label}
            </button>
          ))}
        </div>
        {loading && <span style={{ fontSize: 12, color: "#475569" }}>Updating…</span>}
        {error && (
          <span style={{ fontSize: 12, color: "#ef4444" }}>
            History unavailable (DB not configured)
          </span>
        )}
      </div>

      <PriceChart data={mergedData} symbol={symbol} />
    </div>
  );
};
