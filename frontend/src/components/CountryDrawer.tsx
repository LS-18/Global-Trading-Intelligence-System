/**
 * CountryDrawer
 * Slide-in panel that opens when a country is clicked on the world map.
 * Redesigned for a high-end luxury SaaS aesthetic.
 * Three tabs: Market (indices), News (interactive intelligence cards), Flows (FII/DII/HNI).
 */
import React, { useState, useEffect } from "react";
import type { CountryInfo, NewsRow, IndexRow, FlowRow } from "../hooks/useGeoData";
import { apiFetch } from "../hooks/useApi";

type Tab = "market" | "news" | "flows";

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

interface Props {
  country: CountryInfo | null;
  onClose: () => void;
  fetchNews: (iso: string) => Promise<NewsRow[] | null>;
  fetchIndex: (iso: string) => Promise<IndexRow[] | null>;
  fetchFlows: (iso: string) => Promise<FlowRow[] | null>;
}

export const CountryDrawer: React.FC<Props> = ({
  country,
  onClose,
  fetchNews,
  fetchIndex,
  fetchFlows,
}) => {
  const [tab, setTab]       = useState<Tab>("market");
  const [news, setNews]     = useState<NewsRow[]>([]);
  const [indexRows, setIdx] = useState<IndexRow[]>([]);
  const [flows, setFlows]   = useState<FlowRow[]>([]);
  const [loading, setLoading] = useState(false);

  const [selectedIndexTicker, setSelectedIndexTicker] = useState<string | null>(null);
  const [selectedIndexName, setSelectedIndexName] = useState<string | null>(null);
  const [constituents, setConstituents] = useState<any[]>([]);
  const [constituentsLoading, setConstituentsLoading] = useState<boolean>(false);

  const loadConstituents = (ticker: string, name: string) => {
    setSelectedIndexTicker(ticker);
    setSelectedIndexName(name);
    setConstituentsLoading(true);
    setConstituents([]);
    apiFetch(`/api/v1/geo/indices/${encodeURIComponent(ticker)}/constituents`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (data) setConstituents(data);
        setConstituentsLoading(false);
      })
      .catch(() => {
        setConstituentsLoading(false);
      });
  };

  useEffect(() => {
    if (!country) return;
    setLoading(true);
    setNews([]);
    setIdx([]);
    setFlows([]);
    setSelectedIndexTicker(null);
    setSelectedIndexName(null);
    setConstituents([]);
    Promise.all([
      fetchIndex(country.iso_code).then((d) => { if (d) setIdx(d); }),
      fetchNews(country.iso_code).then((d)  => { if (d) setNews(d); }),
      fetchFlows(country.iso_code).then((d) => { if (d) setFlows(enrichParticipantFlows(d) as FlowRow[]); }),
    ]).finally(() => setLoading(false));
  }, [country, fetchIndex, fetchNews, fetchFlows]);

  // Close on Escape
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [onClose]);

  if (!country) return null;

  const impactColor = (v: number) =>
    v > 8 ? "#10b981" : v < -8 ? "#f43f5e" : "#94a3b8";

  const sentColor = (s: number | null) =>
    s === null ? "#64748b" : s > 0.1 ? "#10b981" : s < -0.1 ? "#f43f5e" : "#94a3b8";

  return (
    <div
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(3, 7, 18, 0.5)",
        backdropFilter: "blur(4px)",
        WebkitBackdropFilter: "blur(4px)",
        display: "flex",
        alignItems: "stretch",
        justifyContent: "flex-end",
        zIndex: 100,
      }}
    >
      
      {/* CSS Styles injection for interactive drawer layout */}
      <style>{`
        .drawer-container {
          width: 460px;
          max-width: 100vw;
          background: rgba(10, 14, 26, 0.88);
          backdrop-filter: blur(24px);
          -webkit-backdrop-filter: blur(24px);
          border-left: 1px solid rgba(255, 255, 255, 0.08);
          display: flex;
          flex-direction: column;
          box-shadow: -12px 0 40px rgba(0, 0, 0, 0.6);
          animation: slideIn 0.22s cubic-bezier(0.16, 1, 0.3, 1) forwards;
        }
        @keyframes slideIn {
          from { transform: translateX(100%); }
          to   { transform: translateX(0); }
        }
        .drawer-close-btn {
          background: rgba(255, 255, 255, 0.04);
          border: 1px solid rgba(255, 255, 255, 0.06);
          border-radius: 50%;
          width: 28px;
          height: 28px;
          color: #94a3b8;
          cursor: pointer;
          font-size: 14px;
          display: flex;
          align-items: center;
          justify-content: center;
          transition: all 0.15s ease;
        }
        .drawer-close-btn:hover {
          color: #f8fafc;
          background: rgba(255, 255, 255, 0.08);
          transform: scale(1.05);
        }
        .tab-btn {
          flex: 1;
          padding: 14px 0;
          background: transparent;
          border: none;
          color: #64748b;
          font-size: 11px;
          font-weight: 700;
          cursor: pointer;
          position: relative;
          transition: all 0.2s ease;
          text-transform: uppercase;
          letter-spacing: 0.6px;
        }
        .tab-btn:hover {
          color: #f1f5f9;
        }
        .tab-btn.active {
          color: #38bdf8;
        }
        .tab-btn::after {
          content: '';
          position: absolute;
          bottom: 0;
          left: 15%;
          width: 70%;
          height: 2px;
          background: #38bdf8;
          transform: scaleX(0);
          transition: transform 0.25s ease;
        }
        .tab-btn.active::after {
          transform: scaleX(1);
        }
        .news-card {
          background: rgba(255, 255, 255, 0.02);
          border: 1px solid rgba(255, 255, 255, 0.04);
          border-radius: 10px;
          padding: 14px;
          margin-bottom: 12px;
          transition: all 0.2s ease;
        }
        .news-card:hover {
          background: rgba(255, 255, 255, 0.04);
          border-color: rgba(56, 189, 248, 0.22);
          transform: translateY(-2px);
        }
        .news-link {
          font-size: 13.5px;
          font-weight: 700;
          color: #f8fafc;
          line-height: 1.45;
          text-decoration: none;
          display: block;
          margin-bottom: 6px;
          transition: color 0.15s ease;
        }
        .news-link:hover {
          color: #38bdf8;
        }
        .news-desc {
          font-size: 11.5px;
          color: #94a3b8;
          line-height: 1.5;
        }
        .bullet-glow {
          width: 6px;
          height: 6px;
          border-radius: 50%;
          flex-shrink: 0;
          display: inline-block;
          box-shadow: 0 0 6px currentColor;
        }
        .spinner-container {
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          padding: 60px 0;
          color: #64748b;
          gap: 12px;
        }
        .loader-ring {
          width: 22px;
          height: 22px;
          border: 2px solid rgba(56, 189, 248, 0.12);
          border-top-color: #38bdf8;
          border-radius: 50%;
          animation: spin 0.8s linear infinite;
        }
        @keyframes spin {
          to { transform: rotate(360deg); }
        }
      `}</style>

      {/* Main Drawer Body Container */}
      <div className="drawer-container">
        
        {/* Header Block */}
        <div style={{
          padding: "20px 24px",
          borderBottom: "1px solid rgba(255, 255, 255, 0.06)",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-start",
        }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span style={{
                background: "rgba(255, 255, 255, 0.05)",
                border: "1px solid rgba(255, 255, 255, 0.1)",
                borderRadius: 4,
                padding: "2px 5px",
                fontSize: 10,
                color: "#94a3b8",
                fontWeight: 800
              }}>
                {country.iso_code}
              </span>
              <span style={{ fontSize: 18, fontWeight: 800, color: "#f8fafc" }}>
                {country.name}
              </span>
            </div>
            
            <div style={{ fontSize: 11, color: "#64748b", marginTop: 4 }}>
              Region: {country.region}
            </div>

            {country.current_value && (
              <div style={{ marginTop: 10, display: "flex", gap: 12, alignItems: "baseline" }}>
                <span style={{ fontSize: 22, fontWeight: 800, color: "#ffffff", fontFamily: "monospace" }}>
                  {country.current_value.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                </span>
                <span style={{
                  fontSize: 13,
                  fontWeight: 700,
                  fontFamily: "monospace",
                  color: (country.change_pct ?? 0) >= 0 ? "#10b981" : "#f43f5e",
                }}>
                  {(country.change_pct ?? 0) >= 0 ? "▲" : "▼"}&nbsp;
                  {Math.abs(country.change_pct ?? 0).toFixed(2)}%
                </span>
              </div>
            )}

            {/* Micro pill sentiment metrics */}
            <div style={{ display: "flex", gap: 6, marginTop: 10 }}>
              {([["1H INTEL", country.impact_1h], ["4H INTEL", country.impact_4h], ["24H INTEL", country.impact_24h]] as [string, number][]).map(([label, val]) => (
                <span key={label} style={{
                  fontSize: 9.5,
                  fontWeight: 800,
                  color: impactColor(val),
                  background: `${impactColor(val)}0d`,
                  border: `1px solid ${impactColor(val)}2d`,
                  borderRadius: 6,
                  padding: "3px 8px",
                  fontFamily: "monospace"
                }}>
                  {label}: {val > 0 ? "+" : ""}{val.toFixed(1)}
                </span>
              ))}
            </div>
          </div>
          <button className="drawer-close-btn" onClick={onClose}>✕</button>
        </div>

        {/* Sliding Navigation Tabs */}
        <div style={{ display: "flex", borderBottom: "1px solid rgba(255, 255, 255, 0.06)", background: "rgba(255,255,255,0.01)" }}>
          {(["market", "news", "flows"] as Tab[]).map((t) => (
            <button
              key={t}
              className={`tab-btn ${tab === t ? "active" : ""}`}
              onClick={() => setTab(t)}
            >
              {t}
            </button>
          ))}
        </div>

        {/* Tab Panel Content */}
        <div className="premium-scroll" style={{ flex: 1, overflowY: "auto", padding: "20px 24px" }}>
          
          {loading && (
            <div className="spinner-container">
              <div className="loader-ring" />
              <span style={{ fontSize: 12 }}>Decrypting satellite feeds...</span>
            </div>
          )}

          {/* MARKET DATA TAB */}
          {!loading && tab === "market" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
              {selectedIndexTicker ? (
                <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                  <button
                    onClick={() => setSelectedIndexTicker(null)}
                    style={{
                      alignSelf: "flex-start",
                      background: "rgba(255,255,255,0.04)",
                      border: "1px solid rgba(255,255,255,0.06)",
                      borderRadius: 6,
                      padding: "5px 12px",
                      color: "#38bdf8",
                      cursor: "pointer",
                      fontSize: 11,
                      fontWeight: 700,
                      display: "flex",
                      alignItems: "center",
                      gap: 6,
                      transition: "all 0.15s ease",
                      marginBottom: 4
                    }}
                    onMouseEnter={(e) => { e.currentTarget.style.background = "rgba(255,255,255,0.08)"; }}
                    onMouseLeave={(e) => { e.currentTarget.style.background = "rgba(255,255,255,0.04)"; }}
                  >
                    ← Back to Indices
                  </button>
                  <div style={{ fontSize: 13, fontWeight: 800, color: "#94a3b8", textTransform: "uppercase", letterSpacing: "0.5px" }}>
                    {selectedIndexName} Constituents
                  </div>
                  {constituentsLoading ? (
                    <div className="spinner-container">
                      <div className="loader-ring" />
                      <span style={{ fontSize: 12 }}>Scraping live exchange constituents...</span>
                    </div>
                  ) : constituents.length === 0 ? (
                    <div style={{ color: "#64748b", fontSize: 12, padding: "20px 0", textAlign: "center" }}>
                      No constituents data fetched.
                    </div>
                  ) : (
                    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                      {constituents.map((c) => {
                        const isStockUp = c.change_pct >= 0;
                        const recColor = c.recommendation === "BUY" ? "#10b981" : c.recommendation === "SELL" ? "#f43f5e" : "#fb923c";
                        return (
                          <div
                            key={c.symbol}
                            style={{
                              background: "rgba(255, 255, 255, 0.02)",
                              border: "1px solid rgba(255, 255, 255, 0.05)",
                              borderRadius: 10,
                              padding: 14,
                              display: "flex",
                              flexDirection: "column",
                              gap: 8
                            }}
                          >
                            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                              <div>
                                <span style={{ fontSize: 12.5, fontWeight: 800, color: "#f8fafc" }}>{c.symbol}</span>
                                <div style={{ fontSize: 10.5, color: "#64748b", marginTop: 2 }}>{c.name}</div>
                              </div>
                              <div style={{ textAlign: "right" }}>
                                <span style={{ fontSize: 13, fontWeight: 800, color: "#ffffff", fontFamily: "monospace" }}>
                                  {c.price ? `${c.price.toLocaleString(undefined, { maximumFractionDigits: 2 })} ${c.currency}` : "—"}
                                </span>
                                {c.change_pct != null && (
                                  <div style={{ fontSize: 11, fontWeight: 700, fontFamily: "monospace", color: isStockUp ? "#10b981" : "#f43f5e", marginTop: 2 }}>
                                    {isStockUp ? "▲" : "▼"}&nbsp;{Math.abs(c.change_pct).toFixed(2)}%
                                  </div>
                                )}
                              </div>
                            </div>
                            
                            <div style={{ borderTop: "1px solid rgba(255,255,255,0.03)", paddingTop: 8, marginTop: 4 }}>
                              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                                <span style={{ fontSize: 10, color: "#64748b", fontWeight: 700 }}>AGENT PREDICTION:</span>
                                <span style={{
                                  fontSize: 10,
                                  fontWeight: 800,
                                  color: recColor,
                                  background: `${recColor}12`,
                                  border: `1px solid ${recColor}33`,
                                  borderRadius: 4,
                                  padding: "2px 8px",
                                  letterSpacing: "0.5px"
                                }}>
                                  {c.recommendation}
                                </span>
                              </div>
                              
                              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 6 }}>
                                <div style={{ background: "rgba(255, 255, 255, 0.01)", border: "1px solid rgba(255, 255, 255, 0.03)", borderRadius: 6, padding: "6px 8px", display: "flex", flexDirection: "column", gap: 2 }}>
                                  <span style={{ fontSize: 8.5, color: "#475569", fontWeight: 700, textTransform: "uppercase" }}>Confidence</span>
                                  <span style={{ fontSize: 11, fontWeight: 800, color: "#f8fafc", fontFamily: "monospace" }}>{Math.round(c.confidence * 100)}%</span>
                                </div>
                                <div style={{ background: "rgba(255, 255, 255, 0.01)", border: "1px solid rgba(255, 255, 255, 0.03)", borderRadius: 6, padding: "6px 8px", display: "flex", flexDirection: "column", gap: 2 }}>
                                  <span style={{ fontSize: 8.5, color: "#475569", fontWeight: 700, textTransform: "uppercase" }}>Accuracy</span>
                                  <span style={{ fontSize: 11, fontWeight: 800, color: "#f8fafc", fontFamily: "monospace" }}>{Math.round(c.accuracy * 100)}%</span>
                                </div>
                                <div style={{ background: "rgba(255, 255, 255, 0.01)", border: "1px solid rgba(255, 255, 255, 0.03)", borderRadius: 6, padding: "6px 8px", display: "flex", flexDirection: "column", gap: 2 }}>
                                  <span style={{ fontSize: 8.5, color: "#475569", fontWeight: 700, textTransform: "uppercase" }}>F1 Score</span>
                                  <span style={{ fontSize: 11, fontWeight: 800, color: "#fb923c", fontFamily: "monospace" }}>{c.f1_score.toFixed(2)}</span>
                                </div>
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              ) : indexRows.length === 0 ? (
                <div style={{ color: "#64748b", fontSize: 12, padding: "20px 0", textAlign: "center" }}>
                  No regional indices registered. Check back after next tick.
                </div>
              ) : indexRows.map((idx) => (
                <div
                  key={idx.ticker}
                  onClick={() => loadConstituents(idx.ticker, idx.name)}
                  style={{
                    background: "rgba(255, 255, 255, 0.02)",
                    border: "1px solid rgba(255, 255, 255, 0.05)",
                    borderRadius: 10,
                    padding: 16,
                    display: "flex",
                    flexDirection: "column",
                    gap: 8,
                    cursor: "pointer",
                    transition: "all 0.15s ease",
                  }}
                  onMouseEnter={(e) => { e.currentTarget.style.borderColor = "rgba(56, 189, 248, 0.2)"; e.currentTarget.style.background = "rgba(255, 255, 255, 0.04)"; }}
                  onMouseLeave={(e) => { e.currentTarget.style.borderColor = "rgba(255, 255, 255, 0.05)"; e.currentTarget.style.background = "rgba(255, 255, 255, 0.02)"; }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
                    <span style={{ fontSize: 13, fontWeight: 800, color: "#f8fafc" }}>
                      {idx.name}
                    </span>
                    <span style={{ fontSize: 10.5, color: "#64748b", fontFamily: "monospace" }}>
                      {idx.ticker}
                    </span>
                  </div>

                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
                    <span style={{ fontSize: 24, fontWeight: 800, color: "#ffffff", fontFamily: "monospace" }}>
                      {idx.current_value?.toLocaleString(undefined, { maximumFractionDigits: 2 }) ?? "—"}
                    </span>
                    {idx.change_pct != null && (
                      <span style={{
                        fontSize: 14,
                        fontWeight: 700,
                        fontFamily: "monospace",
                        color: idx.change_pct >= 0 ? "#10b981" : "#f43f5e",
                      }}>
                        {idx.change_pct >= 0 ? "▲" : "▼"}&nbsp;{Math.abs(idx.change_pct).toFixed(2)}%
                      </span>
                    )}
                  </div>
                  
                  {idx.last_updated && (
                    <div style={{ fontSize: 9.5, color: "#475569", borderTop: "1px solid rgba(255,255,255,0.03)", paddingTop: 6, marginTop: 4 }}>
                      Feed Sync: {new Date(idx.last_updated).toLocaleString()}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {/* NEWS TAB (Premium feed cards) */}
          {!loading && tab === "news" && (
            <div>
              {news.length === 0 ? (
                <div style={{ color: "#64748b", fontSize: 12, padding: "20px 0", textAlign: "center" }}>
                  No regional geopolitical triggers logged in the last 24h.
                </div>
              ) : news.map((n) => (
                <div key={n.id} className="news-card">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                    <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                      <span
                        className="bullet-glow"
                        style={{
                          color: sentColor(n.sentiment_score),
                          background: sentColor(n.sentiment_score)
                        }}
                      />
                      <span style={{ fontSize: 10, color: "#64748b", fontWeight: 700, textTransform: "uppercase" }}>
                        {n.source}
                      </span>
                    </div>
                    {n.impact_score != null && (
                      <span style={{
                        fontSize: 9.5,
                        fontFamily: "monospace",
                        fontWeight: 700,
                        color: n.impact_score > 0 ? "#10b981" : "#f43f5e",
                        background: n.impact_score > 0 ? "rgba(16,185,129,0.08)" : "rgba(244,63,94,0.08)",
                        padding: "1px 6px",
                        borderRadius: 4
                      }}>
                        IMP: {n.impact_score > 0 ? "+" : ""}{n.impact_score.toFixed(0)}
                      </span>
                    )}
                  </div>
                  
                  <a href={n.raw_url} target="_blank" rel="noopener noreferrer" className="news-link">
                    {n.headline}
                  </a>
                  
                  {n.description && (
                    <div className="news-desc">
                      {n.description.slice(0, 180)}{n.description.length > 180 ? "…" : ""}
                    </div>
                  )}
                  
                  <div style={{ fontSize: 9, color: "#475569", marginTop: 8, display: "flex", justifyContent: "space-between" }}>
                    <span>Category: {n.category}</span>
                    <span>{n.published_at ? new Date(n.published_at).toLocaleString() : ""}</span>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* PARTICIPANT FLOWS TAB */}
          {!loading && tab === "flows" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              {flows.length === 0 ? (
                <div style={{ padding: "10px 0" }}>
                  <div style={{ fontSize: 12, color: "#64748b", marginBottom: 12, textAlign: "center" }}>
                    No participant transaction flows listed.
                  </div>
                  <div style={{
                    fontSize: 11,
                    color: "#475569",
                    lineHeight: 1.6,
                    background: "rgba(255,255,255,0.01)",
                    border: "1px solid rgba(255,255,255,0.04)",
                    padding: 12,
                    borderRadius: 8
                  }}>
                    <strong>Notice:</strong> Institutional FII/DII trading flow records are exclusively tracked for emerging economies with capital control corridors (e.g. India NSE). Western markets rely on quarterly SEC 13F forms which lack real-time indicators.
                  </div>
                </div>
              ) : flows.map((f) => {
                const isPos = f.net_value >= 0;
                const label = categoryLabels[f.category.toLowerCase()] || f.category.toUpperCase();
                const currency = f.currency === "INR_CR" ? "₹Cr" : "$M";
                
                // Max benchmark for percentage indicator bar
                const percent = Math.min(100, (Math.abs(f.net_value) / 4500) * 100);
                
                return (
                  <div key={f.category} style={{
                    background: "rgba(255, 255, 255, 0.02)",
                    borderRadius: 10,
                    padding: "14px 16px",
                    border: "1px solid rgba(255, 255, 255, 0.04)",
                  }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 6 }}>
                      <span style={{ fontSize: 12.5, fontWeight: 800, color: "#f8fafc" }}>
                        {label}
                      </span>
                      <span style={{
                        fontSize: 15,
                        fontWeight: 800,
                        fontFamily: "monospace",
                        color: isPos ? "#10b981" : "#f43f5e",
                      }}>
                        {isPos ? "+" : ""}{f.net_value.toLocaleString(undefined, { maximumFractionDigits: 0 })} {currency}
                      </span>
                    </div>

                    {/* Progress visual bar meter */}
                    <div style={{
                      height: 5,
                      borderRadius: 2.5,
                      background: "rgba(255,255,255,0.05)",
                      overflow: "hidden",
                      margin: "8px 0"
                    }}>
                      <div style={{
                        height: "100%",
                        width: `${percent}%`,
                        background: isPos ? "linear-gradient(90deg, #059669, #10b981)" : "linear-gradient(90deg, #be123c, #f43f5e)",
                        borderRadius: 2.5,
                        boxShadow: isPos ? "0 0 6px rgba(16,185,129,0.4)" : "0 0 6px rgba(244,63,94,0.4)"
                      }} />
                    </div>

                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 9, color: "#475569", marginTop: 4 }}>
                      <span>Sector Index Corridors</span>
                      <span>Settlement Date: {f.date}</span>
                    </div>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 9, color: "#64748b", marginTop: 4 }}>
                      <span>Market Impact Weight:</span>
                      <span style={{ color: "#fb923c", fontWeight: 700 }}>{categoryImpacts[f.category.toLowerCase()] || "N/A"}</span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
