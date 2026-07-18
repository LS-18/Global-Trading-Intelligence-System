export interface SignalSnapshot {
  symbol: string;
  timestamp_ms: number;
  price: string;
  ema_short: string | null;
  ema_long: string | null;
  rsi: string | null;
  bb_upper: string | null;
  bb_middle: string | null;
  bb_lower: string | null;
  vwap: string | null;
  signal: "BUY" | "SELL" | "HOLD" | "NO_DATA";
  confidence: string;
}

export interface AgentQueryResponse {
  answer: string;
  sources: string[];
}
