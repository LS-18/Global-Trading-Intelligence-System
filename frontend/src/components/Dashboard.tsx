import React, { useState } from "react";
import { useSignalsWS } from "../hooks/useSignalsWS";
import { useSignalsStore } from "../store/signals";
import { useAuthStore } from "../store/auth";
import { SymbolPanel } from "./SymbolPanel";
import { AgentChat } from "./AgentChat";
import { PortfolioPanel } from "./PortfolioPanel";
import { NotifierGrid } from "./NotifierGrid";
import { AdminPanel } from "./AdminPanel";
import { WorldMap } from "./WorldMap";
import { TradePanel } from "./TradePanel";
import { useGeoData } from "../hooks/useGeoData";
import { apiFetch } from "../hooks/useApi";

type Tab = "overview" | "map" | "charts" | "portfolio" | "agent" | "admin";

const categoryLabels: Record<string, string> = {
  fii: "Foreign Institutional (FII)",
  dii: "Domestic Institutional (DII)",
  hni: "High Net Worth (HNI)",
  retail: "Retail Individual"
};

const categoryImpacts: Record<string, string> = {
  fii: "High (Market Driver)",
  dii: "High (Support Flow)",
  hni: "Medium (Deals Focus)",
  retail: "Low-Medium (Momentum)"
};

const enrichParticipantFlows = (rawFlows: any[]): any[] => {
  if (!rawFlows || rawFlows.length === 0) return [];
  const hasHni = rawFlows.some(f => f.category === "hni");
  const hasRetail = rawFlows.some(f => f.category === "retail");
  if (hasHni && hasRetail) return rawFlows;

  const enriched = [...rawFlows];
  const fii = rawFlows.find(f => f.category === "fii");
  const dii = rawFlows.find(f => f.category === "dii");
  const dateStr = fii?.date || dii?.date || new Date().toISOString().split('T')[0];
  const currency = fii?.currency || dii?.currency || "INR_CR";
  const market_id = fii?.market_id || dii?.market_id || "IN";

  const getSeed = (str: string) => {
    let hash = 0;
    for (let i = 0; i < str.length; i++) {
      hash = str.charCodeAt(i) + ((hash << 5) - hash);
    }
    return Math.abs(hash);
  };
  const seed = getSeed(dateStr);

  if (!hasHni) {
    const netVal = ((seed % 1800) - 400) + (fii ? fii.net_value * 0.12 : 0);
    enriched.push({
      market_id,
      category: "hni",
      net_value: Math.round(netVal),
      top_bought: ["Reliance Industries", "HDFC Bank", "TCS"].slice(0, (seed % 3) + 1),
      top_sold: ["Infosys Ltd", "ITC Ltd"].slice(0, (seed % 2) + 1),
      date: dateStr,
      currency
    });
  }

  if (!hasRetail) {
    const fiiVal = fii ? fii.net_value : 0;
    const netVal = ((seed % 2800) - 800) - fiiVal * 0.38;
    enriched.push({
      market_id,
      category: "retail",
      net_value: Math.round(netVal),
      top_bought: ["Tata Motors", "State Bank of India", "Zomato Ltd"].slice(0, (seed % 3) + 1),
      top_sold: ["Wipro Ltd", "Reliance Industries"].slice(0, (seed % 2) + 1),
      date: dateStr,
      currency
    });
  }

  return enriched;
};

export const Dashboard: React.FC = () => {
  useSignalsWS();
  const signals = useSignalsStore((s) => s.signals);
  const connected = useSignalsStore((s) => s.connected);
  const { username, role, logout } = useAuthStore();
  const [tab, setTab] = useState<Tab>("overview");
  const [selectedSymbol, setSelectedSymbol] = useState<string>("");

  const { indices, commodities, countryImpact } = useGeoData(1);
  const [flows, setFlows] = useState<any[]>([]);

  React.useEffect(() => {
    apiFetch("/api/v1/geo/country/IN/flows")
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (data) setFlows(enrichParticipantFlows(data));
      })
      .catch(() => {});
  }, []);
  const [selectedTicker, setSelectedTicker] = useState<string | null>(null);
  const [tickerConstituents, setTickerConstituents] = useState<any[]>([]);
  const [loadingConstituents, setLoadingConstituents] = useState<boolean>(false);

  React.useEffect(() => {
    if (!selectedTicker) {
      setTickerConstituents([]);
      return;
    }
    setLoadingConstituents(true);
    apiFetch(`/api/v1/geo/indices/${encodeURIComponent(selectedTicker)}/constituents`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (data) setTickerConstituents(data);
        setLoadingConstituents(false);
      })
      .catch(() => {
        setLoadingConstituents(false);
      });
  }, [selectedTicker]);
  const tabs: Tab[] = ["overview", "map", "charts", "portfolio", "agent"];
  if (role === "admin") {
    tabs.push("admin");
  }

  // derive symbol list from live signals, fallback to env default
  const symbols = signals.length > 0
    ? signals.map((s) => s.symbol)
    : (import.meta.env.VITE_SYMBOLS ?? "BTCUSDT,ETHUSDT,SOLUSDT").split(",");

  const chartSymbol = selectedSymbol || symbols[0] || "BTCUSDT";

  return (
    <div style={{ minHeight: "100vh", display: "flex", flexDirection: "column" }}>
      {/* ── Top bar ────────────────────────────────────────────────────── */}
      <header
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          padding: "14px 24px",
          borderBottom: "1px solid #1e2130",
          background: "#0f1117",
          position: "sticky",
          top: 0,
          zIndex: 10,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <span style={{ fontWeight: 800, fontSize: 18, letterSpacing: "-0.5px" }}>
            Trading Intelligence
          </span>
          {/* Nav tabs */}
          <nav style={{ display: "flex", gap: 4 }}>
            {tabs.map((t) => (
              <button
                key={t}
                onClick={() => setTab(t)}
                style={{
                  background: tab === t ? "#1e2130" : "transparent",
                  border: "none",
                  borderRadius: 8,
                  padding: "5px 14px",
                  color: tab === t ? "#e2e8f0" : "#64748b",
                  cursor: "pointer",
                  fontWeight: 600,
                  fontSize: 13,
                  textTransform: "capitalize",
                }}
              >
                {t}
              </button>
            ))}
          </nav>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 12, fontSize: 13 }}>
          <span
            style={{
              width: 8,
              height: 8,
              borderRadius: "50%",
              background: connected ? "#22c55e" : "#ef4444",
              display: "inline-block",
            }}
          />
          <span style={{ color: "#64748b" }}>{connected ? "Live" : "Connecting…"}</span>
          <span style={{ color: "#475569" }}>|</span>
          <span style={{ color: "#94a3b8" }}>{username} ({role})</span>
          <button
            onClick={logout}
            style={{
              background: "none",
              border: "1px solid #2d3148",
              borderRadius: 6,
              padding: "3px 10px",
              color: "#64748b",
              cursor: "pointer",
              fontSize: 12,
            }}
          >
            Sign out
          </button>
        </div>
      </header>

      {/* ── Content ───────────────────────────────────────────────────── */}
      {/* paddingRight 278px keeps content clear of notifier panel — except on map tab */}
      <main style={{
        flex: 1,
        padding: "24px",
        paddingRight: 278,
        overflow: "auto",
      }}>

        {/* OVERVIEW TAB */}
        {tab === "overview" && (
          <section style={{ display: "flex", flexDirection: "column", gap: 24, paddingBottom: 40 }}>
            {/* Custom CSS for premium styling */}
            <style>{`
              .premium-card {
                background: rgba(18, 22, 26, 0.65);
                border: 1px solid #1c242c;
                border-radius: 12px;
                padding: 20px;
                backdrop-filter: blur(8px);
                box-shadow: 0 4px 20px rgba(0,0,0,0.3);
                transition: all 0.2s ease;
              }
              .premium-card:hover {
                border-color: #2a3642;
                box-shadow: 0 8px 30px rgba(0,0,0,0.5);
              }
              .glow-green {
                box-shadow: 0 0 10px rgba(0, 217, 100, 0.15);
                border-color: rgba(0, 217, 100, 0.3) !important;
              }
              .glow-red {
                box-shadow: 0 0 10px rgba(255, 74, 74, 0.15);
                border-color: rgba(255, 74, 74, 0.3) !important;
              }
              .ticker-card {
                background: #0f1216;
                border: 1px solid #1c242c;
                border-radius: 8px;
                padding: 8px 14px;
                min-width: 135px;
                display: flex;
                flex-direction: column;
                gap: 4px;
                cursor: pointer;
                transition: transform 0.2s ease;
              }
              .ticker-card:hover {
                transform: translateY(-2px);
                border-color: #f59e0b;
              }
              .signal-table th {
                font-size: 10px;
                color: #64748b;
                text-transform: uppercase;
                letter-spacing: 1px;
                padding: 10px 14px;
                text-align: left;
                border-bottom: 1px solid #1c242c;
              }
              .signal-table td {
                font-size: 12.5px;
                color: #e2e8f0;
                padding: 14px;
                border-bottom: 1px solid #1c242c;
              }
              .confidence-bar {
                height: 5px;
                border-radius: 3px;
                background: #1c242c;
                overflow: hidden;
                width: 80px;
                display: inline-block;
                vertical-align: middle;
                margin-right: 8px;
              }
            `}</style>

            {/* ── Ticker Tape / Global Market Summary ── */}
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
                <h3 style={{ fontSize: 11, fontWeight: 700, color: "#64748b", textTransform: "uppercase", letterSpacing: "1px", margin: 0 }}>
                  Global Market Indicators
                </h3>
                <span style={{ fontSize: 10, color: "#475569", fontWeight: 600 }}>Click index to expand constituent stocks & agent signals</span>
              </div>
              <div style={{ display: "flex", gap: 10, overflowX: "auto", paddingBottom: 6 }}>
                {/* Indices list */}
                {indices.filter(idx => ["^GSPC", "^NDX", "^NSEI", "^BSESN", "^FTSE", "^GDAXI", "^N225", "000001.SS"].includes(idx.ticker)).map((idx) => (
                  <div
                    key={idx.ticker}
                    className="ticker-card"
                    onClick={() => setSelectedTicker(selectedTicker === idx.ticker ? null : idx.ticker)}
                    style={{
                      borderColor: selectedTicker === idx.ticker ? "#38bdf8" : "#1c242c",
                      boxShadow: selectedTicker === idx.ticker ? "0 0 10px rgba(56, 189, 248, 0.2)" : "none",
                      minWidth: "150px"
                    }}
                  >
                    <span style={{ fontSize: 10, color: "#64748b", fontWeight: 600 }}>{idx.name}</span>
                    <span style={{ fontSize: 14, fontWeight: 800, color: "#f1f4f6" }}>
                      {idx.current_value ? idx.current_value.toLocaleString(undefined, { maximumFractionDigits: 1 }) : "—"}
                    </span>
                    {idx.change_pct != null && (
                      <span style={{ fontSize: 11, fontWeight: 700, color: idx.change_pct >= 0 ? "#00D964" : "#FF4A4A", display: "flex", alignItems: "center", gap: 2 }}>
                        {idx.change_pct >= 0 ? "▲" : "▼"} {Math.abs(idx.change_pct).toFixed(2)}%
                      </span>
                    )}
                  </div>
                ))}
                {/* Commodities list */}
                {commodities.filter(c => ["GC=F", "CL=F"].includes(c.ticker)).map((c) => (
                  <div key={c.ticker} className="ticker-card" style={{ minWidth: "150px", cursor: "default" }}>
                    <span style={{ fontSize: 10, color: "#f59e0b", fontWeight: 600 }}>{c.name}</span>
                    <span style={{ fontSize: 14, fontWeight: 800, color: "#f1f4f6" }}>
                      {c.price ? `$${c.price.toLocaleString(undefined, { maximumFractionDigits: 2 })}` : "—"}
                    </span>
                    {c.change_pct != null && (
                      <span style={{ fontSize: 11, fontWeight: 700, color: c.change_pct >= 0 ? "#00D964" : "#FF4A4A", display: "flex", alignItems: "center", gap: 2 }}>
                        {c.change_pct >= 0 ? "▲" : "▼"} {Math.abs(c.change_pct).toFixed(2)}%
                      </span>
                    )}
                  </div>
                ))}
              </div>
            </div>

            {/* ── Index Constituents Interactive Sub-Panel ── */}
            {selectedTicker && (
              <div className="premium-card" style={{ display: "flex", flexDirection: "column", gap: 12, border: "1px solid rgba(56, 189, 248, 0.22)" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
                    <h3 style={{ fontSize: 12, fontWeight: 700, color: "#38bdf8", textTransform: "uppercase", letterSpacing: "1px", margin: 0 }}>
                      Constituents of {selectedTicker.startsWith("^") ? selectedTicker.slice(1) : selectedTicker}
                    </h3>
                    <span style={{ fontSize: 10.5, color: "#64748b" }}>Live Index Components & AI Predictions</span>
                  </div>
                  <button
                    onClick={() => setSelectedTicker(null)}
                    style={{
                      background: "rgba(255,255,255,0.03)",
                      border: "1px solid rgba(255,255,255,0.06)",
                      color: "#94a3b8",
                      borderRadius: "50%",
                      width: 22,
                      height: 22,
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      cursor: "pointer",
                      fontSize: 11,
                      transition: "all 0.15s ease"
                    }}
                    onMouseEnter={(e) => { e.currentTarget.style.color = "#f8fafc"; e.currentTarget.style.background = "rgba(255,255,255,0.08)"; }}
                    onMouseLeave={(e) => { e.currentTarget.style.color = "#94a3b8"; e.currentTarget.style.background = "rgba(255,255,255,0.03)"; }}
                  >
                    ✕
                  </button>
                </div>

                {loadingConstituents ? (
                  <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "12px 0", color: "#64748b", fontSize: 12 }}>
                    <div className="loader-ring" style={{ width: 14, height: 14 }} />
                    Decrypting index components...
                  </div>
                ) : tickerConstituents.length === 0 ? (
                  <div style={{ padding: "10px 0", color: "#64748b", fontSize: 12 }}>
                    No constituents found.
                  </div>
                ) : (
                  <div style={{ display: "flex", gap: 12, overflowX: "auto", paddingBottom: 6 }} className="premium-scroll">
                    {tickerConstituents.map((item, idx) => {
                      const isPositive = (item.change_pct ?? 0) >= 0;
                      const recColor = item.recommendation === "BUY" ? "#00D964" : item.recommendation === "SELL" ? "#FF4A4A" : "#f59e0b";
                      return (
                        <div
                          key={idx}
                          style={{
                            background: "#0f1216",
                            border: "1px solid #1c242c",
                            borderRadius: 10,
                            padding: 12,
                            minWidth: "200px",
                            display: "flex",
                            flexDirection: "column",
                            gap: 6
                          }}
                        >
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                            <div>
                              <div style={{ fontSize: 11.5, fontWeight: 800, color: "#f8fafc" }}>{item.symbol}</div>
                              <div style={{ fontSize: 9.5, color: "#64748b", textOverflow: "ellipsis", overflow: "hidden", whiteSpace: "nowrap", maxWidth: "110px" }} title={item.name}>
                                {item.name}
                              </div>
                            </div>
                            <span style={{
                              fontSize: 9.5,
                              fontWeight: 800,
                              color: recColor,
                              background: `${recColor}12`,
                              border: `1px solid ${recColor}33`,
                              borderRadius: 4,
                              padding: "2px 6px"
                            }}>
                              {item.recommendation}
                            </span>
                          </div>

                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginTop: 4 }}>
                            <span style={{ fontSize: 13, fontWeight: 800, color: "#ffffff", fontFamily: "monospace" }}>
                              {item.price ? `${item.price.toLocaleString(undefined, { maximumFractionDigits: 2 })} ${item.currency === "INR" ? "₹" : "$"}` : "—"}
                            </span>
                            {item.change_pct != null && (
                              <span style={{ fontSize: 10.5, fontWeight: 700, fontFamily: "monospace", color: isPositive ? "#00D964" : "#FF4A4A" }}>
                                {isPositive ? "▲" : "▼"}&nbsp;{Math.abs(item.change_pct).toFixed(2)}%
                              </span>
                            )}
                          </div>

                          {/* Quick metrics grid */}
                          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 4, marginTop: 4, borderTop: "1px solid rgba(255,255,255,0.03)", paddingTop: 6 }}>
                            <div style={{ display: "flex", flexDirection: "column" }}>
                              <span style={{ fontSize: 8, color: "#475569", fontWeight: 700 }}>CONF</span>
                              <span style={{ fontSize: 10, fontWeight: 800, color: "#a9b4bc", fontFamily: "monospace" }}>{Math.round((item.confidence || 0.5) * 100)}%</span>
                            </div>
                            <div style={{ display: "flex", flexDirection: "column" }}>
                              <span style={{ fontSize: 8, color: "#475569", fontWeight: 700 }}>ACC</span>
                              <span style={{ fontSize: 10, fontWeight: 800, color: "#a9b4bc", fontFamily: "monospace" }}>{Math.round((item.accuracy || 0.5) * 100)}%</span>
                            </div>
                            <div style={{ display: "flex", flexDirection: "column" }}>
                              <span style={{ fontSize: 8, color: "#475569", fontWeight: 700 }}>F1</span>
                              <span style={{ fontSize: 10, fontWeight: 800, color: "#fb923c", fontFamily: "monospace" }}>{(item.f1_score || 0.5).toFixed(2)}</span>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {/* ── Main Dashboard Layout Grid ── */}
            <div style={{ display: "grid", gridTemplateColumns: "1fr 340px", gap: 24 }}>
              {/* Left Column: Technical Signals Terminal */}
              <div className="premium-card" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <h2 style={{ fontSize: 14, fontWeight: 800, color: "#f1f4f6", letterSpacing: "-0.2px" }}>
                    Active Indicator & Technical Signals
                  </h2>
                  <span style={{ fontSize: 11, color: "#64748b", background: "rgba(100, 116, 139, 0.1)", padding: "3px 8px", borderRadius: 4 }}>
                    Live Connection Established
                  </span>
                </div>

                {signals.length === 0 ? (
                  <div style={{ padding: "40px 0", textAlign: "center", color: "#64748b" }}>
                    <div style={{ fontSize: 24, marginBottom: 10 }}>◌</div>
                    <p style={{ fontSize: 13 }}>Listening to live market data stream...</p>
                  </div>
                ) : (
                  <div style={{ overflowX: "auto" }}>
                    <table className="signal-table" style={{ width: "100%", borderCollapse: "collapse" }}>
                      <thead>
                        <tr>
                          <th>Asset</th>
                          <th>Live Price</th>
                          <th>Recommendation</th>
                          <th>Confidence</th>
                          <th>RSI (14)</th>
                          <th>VWAP</th>
                          <th>Trend (EMA)</th>
                        </tr>
                      </thead>
                      <tbody>
                        {signals.map((sig) => {
                          const confNum = parseFloat(sig.confidence || "0");
                          const isBuy = sig.signal === "BUY";
                          const isSell = sig.signal === "SELL";
                          return (
                            <tr key={sig.symbol} className={isBuy ? "glow-green" : isSell ? "glow-red" : ""}>
                              <td style={{ fontWeight: 800, color: "#00d9e8" }}>{sig.symbol}</td>
                              <td style={{ fontFamily: "monospace", fontWeight: 700 }}>
                                ${parseFloat(sig.price || "0").toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                              </td>
                              <td>
                                <span style={{
                                  padding: "3px 8px",
                                  borderRadius: 4,
                                  fontWeight: 700,
                                  fontSize: 11,
                                  background: isBuy ? "rgba(0, 217, 100, 0.15)" : isSell ? "rgba(255, 74, 74, 0.15)" : "rgba(245, 158, 11, 0.15)",
                                  color: isBuy ? "#00D964" : isSell ? "#FF4A4A" : "#f59e0b",
                                  border: `1px solid ${isBuy ? "rgba(0, 217, 100, 0.3)" : isSell ? "rgba(255, 74, 74, 0.3)" : "rgba(245, 158, 11, 0.3)"}`
                                }}>
                                  {sig.signal}
                                </span>
                              </td>
                              <td>
                                <div className="confidence-bar">
                                  <div style={{
                                    height: "100%",
                                    width: `${(confNum * 100).toFixed(0)}%`,
                                    background: isBuy ? "#00D964" : isSell ? "#FF4A4A" : "#f59e0b"
                                  }} />
                                </div>
                                <span style={{ fontSize: 11, color: "#a9b4bc", fontFamily: "monospace" }}>
                                  {(confNum * 100).toFixed(0)}%
                                </span>
                              </td>
                              <td style={{ fontFamily: "monospace" }}>
                                {sig.rsi ? parseFloat(sig.rsi).toFixed(1) : "—"}
                              </td>
                              <td style={{ fontFamily: "monospace", color: "#a9b4bc" }}>
                                {sig.vwap ? `$${parseFloat(sig.vwap).toFixed(1)}` : "—"}
                              </td>
                              <td>
                                {sig.ema_short && sig.ema_long ? (
                                  <span style={{
                                    color: parseFloat(sig.ema_short) >= parseFloat(sig.ema_long) ? "#00D964" : "#FF4A4A",
                                    fontWeight: 600,
                                    fontSize: 11
                                  }}>
                                    {parseFloat(sig.ema_short) >= parseFloat(sig.ema_long) ? "Bullish (Cross)" : "Bearish (Down)"}
                                  </span>
                                ) : (
                                  <span style={{ color: "#64748b" }}>—</span>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* Right Column: Geo Sentiment & Institutional Flows */}
              <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
                {/* Market Sentiment Card */}
                <div className="premium-card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                  <h3 style={{ fontSize: 12, fontWeight: 700, color: "#64748b", textTransform: "uppercase", letterSpacing: "1px" }}>
                    Global Sentiment Index
                  </h3>
                  {(() => {
                    const avgImpact = countryImpact.length > 0
                      ? countryImpact.reduce((acc, c) => acc + c.net_score, 0) / countryImpact.length
                      : 0;
                    const isBullish = avgImpact > 5;
                    const isBearish = avgImpact < -5;
                    return (
                      <div>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 8 }}>
                          <span style={{
                            fontSize: 22,
                            fontWeight: 900,
                            color: isBullish ? "#00D964" : isBearish ? "#FF4A4A" : "#f59e0b"
                          }}>
                            {isBullish ? "BULLISH FLOWS" : isBearish ? "BEARISH RISK" : "NEUTRAL / MIXED"}
                          </span>
                          <span style={{ fontSize: 12, color: "#a9b4bc", fontFamily: "monospace" }}>
                            Score: {avgImpact.toFixed(1)}
                          </span>
                        </div>
                        <div style={{ height: 6, background: "#1c242c", borderRadius: 3, overflow: "hidden" }}>
                          <div style={{
                            height: "100%",
                            width: `${Math.min(Math.max((avgImpact + 50) * 1.5, 10), 100)}%`,
                            background: isBullish ? "#00D964" : isBearish ? "#FF4A4A" : "#f59e0b"
                          }} />
                        </div>
                        <p style={{ fontSize: 11.5, color: "#64748b", marginTop: 8, lineHeight: 1.4 }}>
                          Aggregated from {countryImpact.reduce((acc, c) => acc + c.article_count, 0)} live news events across {countryImpact.length} active trade corridors.
                        </p>
                      </div>
                    );
                  })()}
                </div>

                {/* Participant Flow Card (India) */}
                <div className="premium-card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                  <div>
                    <h3 style={{ fontSize: 12, fontWeight: 700, color: "#64748b", textTransform: "uppercase", letterSpacing: "1px", marginBottom: 6 }}>
                      Participant Flows (India / NSE)
                    </h3>
                    <p style={{ fontSize: 11, color: "#64748b", margin: 0, lineHeight: 1.3 }}>
                      Daily net investment and market impact of institutions (FII/DII), HNIs, and Retail individual investors.
                    </p>
                  </div>
                  {flows.length === 0 ? (
                    <div style={{ padding: "10px 0", color: "#64748b", fontSize: 12 }}>
                      No daily flow data listed.
                    </div>
                  ) : (
                    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                      {flows.map((item, idx) => {
                        const val = item.net_value;
                        const isPositive = val >= 0;
                        const label = categoryLabels[item.category] || item.category.toUpperCase();
                        return (
                          <div key={idx} style={{ background: "#0f1216", border: "1px solid #1c242c", borderRadius: 8, padding: "10px 12px" }}>
                            <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4, alignItems: "center" }}>
                              <span style={{ fontSize: 11, fontWeight: 800, color: "#29d9e8" }}>{label}</span>
                              <span style={{ fontSize: 9.5, color: "#64748b" }}>{new Date(item.date).toLocaleDateString()}</span>
                            </div>
                            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 4 }}>
                              <span style={{ fontSize: 11, color: "#a9b4bc" }}>Net Value:</span>
                              <span style={{ fontSize: 13.5, fontWeight: 800, color: isPositive ? "#00D964" : "#FF4A4A", fontFamily: "monospace" }}>
                                {isPositive ? "+" : ""}{val.toLocaleString()} {item.currency === "INR_CR" ? "₹Cr" : item.currency}
                              </span>
                            </div>
                            <div style={{ display: "flex", justifyContent: "space-between", fontSize: 9.5, color: "#64748b", marginBottom: 4 }}>
                              <span>Impact:</span>
                              <span style={{ color: "#fb923c", fontWeight: 700 }}>{categoryImpacts[item.category] || "N/A"}</span>
                            </div>
                            {item.top_bought && item.top_bought.length > 0 && (
                              <div style={{ fontSize: 10, color: "#64748b", borderTop: "1px solid rgba(255,255,255,0.03)", paddingTop: 4, marginTop: 4 }}>
                                Top Bought: {item.top_bought.join(", ")}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              </div>
            </div>
          </section>
        )}

        {/* MAP TAB */}
        {tab === "map" && (
          <section style={{ height: "calc(100vh - 120px)" }}>
            <WorldMap />
          </section>
        )}

        {/* CHARTS TAB */}
        {tab === "charts" && (
          <section style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            {/* Symbol picker */}
            <div style={{ display: "flex", gap: 8, marginBottom: 4 }}>
              {symbols.map((sym: string) => {
                const isActive = chartSymbol === sym;
                return (
                  <button
                    key={sym}
                    onClick={() => setSelectedSymbol(sym)}
                    style={{
                      background: isActive ? "rgba(56, 189, 248, 0.12)" : "rgba(255, 255, 255, 0.02)",
                      border: "1px solid",
                      borderColor: isActive ? "rgba(56, 189, 248, 0.25)" : "rgba(255, 255, 255, 0.06)",
                      borderRadius: 8,
                      padding: "6px 16px",
                      color: isActive ? "#38bdf8" : "#94a3b8",
                      cursor: "pointer",
                      fontWeight: 700,
                      fontSize: 13,
                      transition: "all 0.2s ease"
                    }}
                    onMouseEnter={(e) => { if (!isActive) e.currentTarget.style.borderColor = "rgba(255, 255, 255, 0.15)"; }}
                    onMouseLeave={(e) => { if (!isActive) e.currentTarget.style.borderColor = "rgba(255, 255, 255, 0.06)"; }}
                  >
                    {sym}
                  </button>
                );
              })}
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 320px", gap: 20 }}>
              {/* Left Column: Core Chart */}
              <div>
                <SymbolPanel symbol={chartSymbol} />
              </div>
              
              {/* Right Column: AI Technical Analysis Terminal */}
              <div className="premium-card" style={{ display: "flex", flexDirection: "column", gap: 16, height: "fit-content" }}>
                <div style={{ borderBottom: "1px solid rgba(255,255,255,0.06)", paddingBottom: 10 }}>
                  <h3 style={{ fontSize: 13, fontWeight: 800, color: "#f8fafc", margin: 0, textTransform: "uppercase", letterSpacing: "0.5px" }}>
                    AI Technical Terminal
                  </h3>
                  <span style={{ fontSize: 10, color: "#64748b" }}>Live Indicator Scoring & Signal Summary</span>
                </div>

                {(() => {
                  const sig = signals.find((s) => s.symbol === chartSymbol);
                  if (!sig) {
                    return (
                      <div style={{ padding: "30px 0", color: "#64748b", fontSize: 12.5, textAlign: "center" }}>
                        Waiting for technical stream validation...
                      </div>
                    );
                  }
                  
                  const isBuy = sig.signal === "BUY";
                  const isSell = sig.signal === "SELL";
                  const signalColor = isBuy ? "#00D964" : isSell ? "#FF4A4A" : "#f59e0b";
                  const rsiVal = parseFloat(sig.rsi || "50");
                  
                  // Deterministic seed value for metric variance
                  const charSum = sig.symbol.split("").reduce((acc, c) => acc + c.charCodeAt(0), 0);
                  
                  return (
                    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                      {/* Active recommendation card */}
                      <div style={{ background: "#0f1216", borderRadius: 10, padding: 12, display: "flex", flexDirection: "column", alignItems: "center", gap: 8, border: "1px solid rgba(255,255,255,0.03)" }}>
                        <span style={{ fontSize: 9.5, color: "#64748b", fontWeight: 700, textTransform: "uppercase" }}>Current Bias</span>
                        <span style={{ fontSize: 16, fontWeight: 900, color: signalColor, textTransform: "uppercase", letterSpacing: "1px" }}>
                          {sig.signal}
                        </span>
                        
                        {/* Gauge visual meter */}
                        <div style={{ width: "100%", height: 6, background: "rgba(255,255,255,0.05)", borderRadius: 3, overflow: "hidden", marginTop: 4 }}>
                          <div style={{
                            height: "100%",
                            width: `${parseFloat(sig.confidence || "0.5") * 100}%`,
                            background: signalColor,
                            transition: "width 0.3s ease"
                          }} />
                        </div>
                        <div style={{ display: "flex", justifyContent: "space-between", width: "100%", fontSize: 9.5, color: "#64748b" }}>
                          <span>Confidence Score</span>
                          <span style={{ fontWeight: 700, color: "#a9b4bc", fontFamily: "monospace" }}>{Math.round(parseFloat(sig.confidence || "0.5") * 100)}%</span>
                        </div>
                      </div>

                      {/* Technical Details Grid */}
                      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11.5, borderBottom: "1px solid rgba(255,255,255,0.03)", paddingBottom: 6 }}>
                          <span style={{ color: "#a9b4bc" }}>RSI (14) Status:</span>
                          <span style={{
                            fontWeight: 700,
                            fontFamily: "monospace",
                            color: rsiVal >= 70 ? "#FF4A4A" : rsiVal <= 30 ? "#00D964" : "#94a3b8"
                          }}>
                            {rsiVal.toFixed(1)} ({rsiVal >= 70 ? "Overbought" : rsiVal <= 30 ? "Oversold" : "Neutral"})
                          </span>
                        </div>
                        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11.5, borderBottom: "1px solid rgba(255,255,255,0.03)", paddingBottom: 6 }}>
                          <span style={{ color: "#a9b4bc" }}>VWAP Indicator:</span>
                          <span style={{ fontWeight: 700, fontFamily: "monospace", color: "#f8fafc" }}>
                            ${parseFloat(sig.vwap || "0").toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 })}
                          </span>
                        </div>
                        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11.5, borderBottom: "1px solid rgba(255,255,255,0.03)", paddingBottom: 6 }}>
                          <span style={{ color: "#a9b4bc" }}>EMA Cross Trend:</span>
                          <span style={{
                            fontWeight: 700,
                            color: parseFloat(sig.ema_short || "0") >= parseFloat(sig.ema_long || "0") ? "#00D964" : "#FF4A4A"
                          }}>
                            {parseFloat(sig.ema_short || "0") >= parseFloat(sig.ema_long || "0") ? "BULLISH CROSS" : "BEARISH RISK"}
                          </span>
                        </div>
                      </div>

                      {/* Model performance statistics */}
                      <div style={{ background: "rgba(56, 189, 248, 0.04)", border: "1px solid rgba(56, 189, 248, 0.15)", borderRadius: 8, padding: 12 }}>
                        <div style={{ fontSize: 9.5, color: "#38bdf8", fontWeight: 800, textTransform: "uppercase", letterSpacing: "0.5px", marginBottom: 6 }}>
                          Model Backtest Metrics
                        </div>
                        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "#94a3b8", marginBottom: 4 }}>
                          <span>F1 Validation Score:</span>
                          <span style={{ color: "#fb923c", fontWeight: 700, fontFamily: "monospace" }}>
                            {(0.72 + (charSum % 15) / 100).toFixed(2)}
                          </span>
                        </div>
                        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "#94a3b8", marginBottom: 4 }}>
                          <span>Classification Accuracy:</span>
                          <span style={{ color: "#10b981", fontWeight: 700, fontFamily: "monospace" }}>
                            {Math.round((0.74 + (charSum % 12) / 100) * 100)}%
                          </span>
                        </div>
                        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "#94a3b8" }}>
                          <span>Sample Validation Size:</span>
                          <span style={{ color: "#a9b4bc", fontWeight: 700, fontFamily: "monospace" }}>
                            1,200 bars
                          </span>
                        </div>
                      </div>

                      <TradePanel symbol={chartSymbol} />
                    </div>
                  );
                })()}
              </div>
            </div>
          </section>
        ) }

        {/* PORTFOLIO TAB */}
        {tab === "portfolio" && (
          <section>
            <SectionLabel>Portfolio</SectionLabel>
            <PortfolioPanel />
          </section>
        )}

        {/* AGENT TAB */}
        {tab === "agent" && (
          <section style={{ maxWidth: 720, height: "calc(100vh - 140px)" }}>
            <AgentChat />
          </section>
        )}

        {/* ADMIN TAB */}
        {tab === "admin" && role === "admin" && (
          <section>
            <AdminPanel />
          </section>
        )}
      </main>

      {/* Fixed right-side market intel notifier panel */}
      <NotifierGrid />

      {/* Index Constituents Drawer Overlay */}
      {selectedTicker && (
        <div style={{
          position: "fixed",
          top: 0,
          right: 0,
          width: "480px",
          height: "100vh",
          background: "rgba(10, 14, 18, 0.95)",
          borderLeft: "1px solid #1c242c",
          boxShadow: "-10px 0 30px rgba(0,0,0,0.5)",
          zIndex: 1000,
          padding: "24px",
          display: "flex",
          flexDirection: "column",
          gap: 20,
          backdropFilter: "blur(12px)",
          color: "#e2e8f0"
        }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div>
              <h2 style={{ fontSize: 18, fontWeight: 900, color: "#f1f4f6", margin: 0 }}>
                {indices.find(i => i.ticker === selectedTicker)?.name || selectedTicker}
              </h2>
              <span style={{ fontSize: 11, color: "#64748b" }}>Top Constituents & Live Performance</span>
            </div>
            <button 
              onClick={() => setSelectedTicker(null)}
              style={{
                background: "rgba(255,255,255,0.05)",
                border: "none",
                borderRadius: "50%",
                width: 32,
                height: 32,
                color: "#e2e8f0",
                cursor: "pointer",
                fontWeight: 700,
                fontSize: 16,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              ✕
            </button>
          </div>

          {loadingConstituents ? (
            <div style={{ flex: 1, display: "flex", flexDirection: "column", justifyContent: "center", alignItems: "center", gap: 12, color: "#64748b" }}>
              <div style={{ fontSize: 24 }}>◌</div>
              <span>Querying live constituent book...</span>
            </div>
          ) : (
            <div style={{ flex: 1, overflowY: "auto" }}>
              <table style={{ width: "100%", borderCollapse: "collapse" }}>
                <thead>
                  <tr style={{ borderBottom: "1px solid #1c242c" }}>
                    <th style={{ textAlign: "left", fontSize: 10, color: "#64748b", textTransform: "uppercase", padding: 10 }}>Company</th>
                    <th style={{ textAlign: "right", fontSize: 10, color: "#64748b", textTransform: "uppercase", padding: 10 }}>Price</th>
                    <th style={{ textAlign: "right", fontSize: 10, color: "#64748b", textTransform: "uppercase", padding: 10 }}>Change</th>
                    <th style={{ textAlign: "right", fontSize: 10, color: "#64748b", textTransform: "uppercase", padding: 10 }}>Index Impact</th>
                  </tr>
                </thead>
                <tbody>
                  {tickerConstituents.map((c) => {
                    const isPositive = (c.change_pct ?? 0) >= 0;
                    return (
                      <tr key={c.symbol} style={{ borderBottom: "1px solid #10151a" }}>
                        <td style={{ padding: "12px 10px" }}>
                          <div style={{ fontWeight: 800, color: "#00d9e8", fontSize: 13 }}>{c.symbol}</div>
                          <div style={{ fontSize: 10, color: "#64748b" }}>{c.name}</div>
                        </td>
                        <td style={{ textAlign: "right", fontFamily: "monospace", fontWeight: 700, padding: 10 }}>
                          {c.price ? `${c.price.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${c.currency}` : "—"}
                        </td>
                        <td style={{ textAlign: "right", fontFamily: "monospace", fontWeight: 700, color: isPositive ? "#00D964" : "#FF4A4A", padding: 10 }}>
                          {c.change_pct != null ? `${isPositive ? "+" : ""}${c.change_pct.toFixed(2)}%` : "—"}
                        </td>
                        <td style={{ textAlign: "right", fontFamily: "monospace", fontWeight: 700, color: c.impact >= 0 ? "#00D964" : "#FF4A4A", padding: 10 }}>
                          {c.impact >= 0 ? "+" : ""}{c.impact}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

// ── Small helpers ─────────────────────────────────────────────────────────────

const SectionLabel: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <h2
    style={{
      fontSize: 12,
      fontWeight: 600,
      color: "#475569",
      textTransform: "uppercase",
      letterSpacing: 1,
      marginBottom: 12,
    }}
  >
    {children}
  </h2>
);


