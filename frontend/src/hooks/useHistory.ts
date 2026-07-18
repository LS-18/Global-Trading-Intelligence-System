import { useState, useEffect, useCallback } from "react";
import { apiFetch } from "./useApi";

export interface BarRow {
  timestamp_ms: number;
  symbol: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface SignalRow {
  timestamp_ms: number;
  symbol: string;
  price: number;
  ema_short: number | null;
  ema_long: number | null;
  rsi: number | null;
  bb_upper: number | null;
  bb_middle: number | null;
  bb_lower: number | null;
  macd_line: number | null;
  macd_signal: number | null;
  macd_hist: number | null;
  atr: number | null;
  signal: string;
  confidence: number;
}

export function useSignalHistory(symbol: string, minutes = 120) {
  const [data, setData] = useState<SignalRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetch_ = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch(
        `/api/v1/history/signals/${symbol}?minutes=${minutes}&limit=500`
      );
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      setData(json);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }, [symbol, minutes]);

  useEffect(() => {
    fetch_();
    const id = setInterval(fetch_, 30_000); // refresh every 30s
    return () => clearInterval(id);
  }, [fetch_]);

  return { data, loading, error, refresh: fetch_ };
}

export function useBarHistory(symbol: string, minutes = 120) {
  const [data, setData] = useState<BarRow[]>([]);
  const [loading, setLoading] = useState(false);

  const fetch_ = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch(
        `/api/v1/history/bars/${symbol}?minutes=${minutes}&limit=500`
      );
      if (!res.ok) return;
      setData(await res.json());
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }, [symbol, minutes]);

  useEffect(() => {
    fetch_();
    const id = setInterval(fetch_, 30_000);
    return () => clearInterval(id);
  }, [fetch_]);

  return { data, loading };
}
