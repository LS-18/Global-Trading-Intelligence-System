/**
 * NotifierGrid
 * Fixed right-side panel exactly matching the market-intel-dashboard design.
 * 5 sections: Signals, News, Oil & Energy, Commodities, Crypto
 * Each card rotates through items every 4.5s.
 * Click → right-side drawer with all items + expandable detail panel.
 */

import React, {
  useState,
  useEffect,
  useCallback,
} from "react";
import { useSignalsStore } from "../store/signals";
import type { SignalSnapshot } from "../types";
import { useNewsData } from "../hooks/useNewsData";

// ── Types ─────────────────────────────────────────────────────────────────────

interface NotifierItem {
  m: number;        // minutes ago
  tag: string;
  h: string;        // headline
  s: "pos" | "neg" | "neu";
  score: number;    // -100 to +100
  url?: string;
  description?: string;
}

interface Section {
  key: string;
  go: string;       // short code e.g. "SIGS"
  label: string;
  tagged: string;
  items: NotifierItem[];
  moreItems: NotifierItem[];
}

// ── Static market-intel sections (mirrors the reference HTML) ─────────────────

const STATIC_SECTIONS: Section[] = [
  {
    key: "news",
    go: "NEWS",
    label: "Global News",
    tagged: "<GO>",
    items: [
      { m: 9,   tag: "USA",    h: "Fed officials signal openness to a September rate cut",         s: "pos", score: 78 },
      { m: 28,  tag: "EU",     h: "Eurozone inflation cools more than expected in June print",     s: "pos", score: 64 },
      { m: 53,  tag: "CHN",    h: "China factory activity contracts for third straight month",     s: "neg", score: -71 },
      { m: 80,  tag: "IND",    h: "India services PMI hits 14-month high on strong new orders",   s: "pos", score: 69 },
      { m: 112, tag: "UK",     h: "BoE policymaker hints at gradual, data-dependent easing path", s: "neu", score: 12 },
      { m: 150, tag: "JPN",    h: "Yen slides past key level as BoJ holds rates steady",          s: "neg", score: -45 },
    ],
    moreItems: [
      { m: 175, tag: "BRA",  h: "Brazil central bank holds rates, flags inflation risks",              s: "neu", score: 9 },
      { m: 200, tag: "RUS",  h: "Ruble weakens further amid renewed sanctions chatter",               s: "neg", score: -38 },
      { m: 225, tag: "AUS",  h: "Australia jobs data beats forecasts, RBA rate-cut bets trimmed",     s: "pos", score: 41 },
      { m: 250, tag: "CAN",  h: "Canada housing starts slow for second consecutive month",            s: "neg", score: -22 },
      { m: 280, tag: "ZAF",  h: "South Africa rand rallies on stronger-than-expected trade balance",  s: "pos", score: 33 },
      { m: 305, tag: "MEX",  h: "Mexico peso steady ahead of central bank rate decision",            s: "neu", score: 4 },
      { m: 335, tag: "KOR",  h: "South Korea exports rise on strong semiconductor demand",           s: "pos", score: 52 },
      { m: 360, tag: "IDN",  h: "Indonesia rupiah under pressure as capital outflows continue",      s: "neg", score: -29 },
    ],
  },
  {
    key: "oil",
    go: "OIL",
    label: "Oil & Energy",
    tagged: "<GO>",
    items: [
      { m: 12,  tag: "BRENT",  h: "Brent crude climbs on renewed Middle East supply concerns",       s: "pos", score: 66 },
      { m: 45,  tag: "WTI",    h: "WTI holds above $82 as US crude stockpiles fall sharply",        s: "pos", score: 58 },
      { m: 70,  tag: "OPEC+",  h: "OPEC+ signals no near-term change to production quotas",         s: "neu", score: 14 },
      { m: 108, tag: "NATGAS", h: "Natural gas slumps on mild weather forecasts across Europe",     s: "neg", score: -49 },
      { m: 137, tag: "RUS",    h: "Russian pipeline outage adds fresh volatility to crude futures", s: "pos", score: 61 },
      { m: 170, tag: "SAU",    h: "Saudi Aramco trims official selling price for Asian buyers",     s: "neg", score: -28 },
    ],
    moreItems: [
      { m: 210, tag: "IRAQ", h: "Iraq crude exports steady despite regional tensions",          s: "neu", score: 7 },
      { m: 245, tag: "NOR",  h: "Norway output rises as new North Sea field comes online",      s: "neg", score: -19 },
      { m: 280, tag: "USA",  h: "US rig count falls for third straight week",                   s: "pos", score: 24 },
      { m: 320, tag: "UAE",  h: "UAE signals support for extended OPEC+ output restraint",     s: "pos", score: 31 },
    ],
  },
  {
    key: "commodities",
    go: "COMD",
    label: "Commodities",
    tagged: "<GO>",
    items: [
      { m: 20,  tag: "GOLD",   h: "Gold hovers near record high on safe-haven demand",                  s: "pos", score: 55 },
      { m: 50,  tag: "SILVER", h: "Silver tracks gold higher, industrial demand adds support",           s: "pos", score: 47 },
      { m: 75,  tag: "COPPER", h: "Copper prices dip as Chinese demand data disappoints",               s: "neg", score: -39 },
      { m: 110, tag: "WHEAT",  h: "Wheat futures rise on weather concerns in key growing regions",      s: "pos", score: 34 },
      { m: 129, tag: "COFFEE", h: "Coffee prices spike on Brazil frost warnings",                       s: "pos", score: 57 },
      { m: 165, tag: "COCOA",  h: "Cocoa retreats from highs as West African output recovers",          s: "neg", score: -31 },
    ],
    moreItems: [
      { m: 195, tag: "PLAT",  h: "Platinum climbs on supply disruption fears from South Africa", s: "pos", score: 29 },
      { m: 230, tag: "CORN",  h: "Corn futures ease as US crop conditions improve",              s: "neg", score: -17 },
      { m: 270, tag: "SUGAR", h: "Sugar prices firm on lower Brazilian output estimates",        s: "pos", score: 26 },
      { m: 300, tag: "ALUM",  h: "Aluminum slips on rising global inventory levels",            s: "neg", score: -21 },
    ],
  },
  {
    key: "indices",
    go: "INDX",
    label: "Major Indices",
    tagged: "<GO>",
    items: [
      { m: 5,   tag: "S&P500",  h: "S&P 500 opens higher, tech leads on rate-cut optimism",      s: "pos", score: 62 },
      { m: 30,  tag: "NIFTY50", h: "Nifty 50 extends gains, banking stocks rally on earnings",   s: "pos", score: 59 },
      { m: 55,  tag: "FTSE100", h: "FTSE 100 slips as energy majors weigh on the index",         s: "neg", score: -27 },
      { m: 90,  tag: "NIKKEI",  h: "Nikkei falls on stronger yen and weak export outlook",       s: "neg", score: -44 },
      { m: 122, tag: "DAX",     h: "DAX steady ahead of German industrial production data",       s: "neu", score: 6 },
      { m: 160, tag: "HSI",     h: "Hang Seng drops on renewed property sector concerns",        s: "neg", score: -53 },
    ],
    moreItems: [
      { m: 190, tag: "SENSEX",  h: "Sensex tracks Nifty higher on broad-based buying",       s: "pos", score: 48 },
      { m: 220, tag: "CAC40",   h: "CAC 40 little changed ahead of ECB commentary",          s: "neu", score: 5 },
      { m: 255, tag: "ASX200",  h: "ASX 200 gains on strength in mining stocks",             s: "pos", score: 37 },
      { m: 290, tag: "BOVESPA", h: "Bovespa slides on political uncertainty concerns",       s: "neg", score: -34 },
    ],
  },
  {
    key: "crypto",
    go: "CRPT",
    label: "Crypto",
    tagged: "<GO>",
    items: [
      { m: 0,   tag: "BTC",  h: "Bitcoin breaks above key resistance on ETF inflow data",          s: "pos", score: 70 },
      { m: 35,  tag: "ETH",  h: "Ethereum gains as network upgrade activation date confirmed",      s: "pos", score: 54 },
      { m: 62,  tag: "SOL",  h: "Solana dips after brief network congestion incident",             s: "neg", score: -36 },
      { m: 100, tag: "REG",  h: "Regulator proposes new custody rules for digital asset funds",   s: "neu", score: -9 },
      { m: 130, tag: "XRP",  h: "XRP rallies on favorable court filing update",                   s: "pos", score: 48 },
      { m: 168, tag: "STBL", h: "Major stablecoin issuer reports reserve audit results",          s: "neu", score: 11 },
    ],
    moreItems: [
      { m: 205, tag: "DOGE", h: "Dogecoin rallies on renewed retail trading interest",        s: "pos", score: 22 },
      { m: 240, tag: "ADA",  h: "Cardano upgrade proposal gains community support",           s: "pos", score: 18 },
      { m: 275, tag: "BNB",  h: "Binance Coin steady as exchange volumes hold firm",         s: "neu", score: 3 },
      { m: 310, tag: "DEFI", h: "DeFi protocol reports minor exploit, funds reportedly safe", s: "neg", score: -27 },
    ],
  },
];

// ── Helpers ───────────────────────────────────────────────────────────────────

function istTime(minutesAgo: number): string {
  const d = new Date(Date.now() - minutesAgo * 60000);
  return (
    d.toLocaleTimeString("en-GB", {
      timeZone: "Asia/Kolkata",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }) + " IST"
  );
}

function sentimentLabel(s: "pos" | "neg" | "neu") {
  return s === "pos" ? "Positive" : s === "neg" ? "Negative" : "Neutral";
}

function impactLabel(score: number) {
  const a = Math.abs(score);
  if (a >= 60) return "High impact";
  if (a >= 30) return "Moderate impact";
  return "Low impact";
}

function scoreColor(s: "pos" | "neg" | "neu") {
  return s === "pos" ? "#00D964" : s === "neg" ? "#FF4A4A" : "#A9B4BC";
}

/** 5-tier magnitude-aware color — mirrors the reference HTML's impactClass() */
function impactColor(score: number): string {
  const a = Math.abs(score);
  if (a >= 60) return score >= 0 ? "#00D964" : "#FF4A4A";   // high
  if (a >= 30) return score >= 0 ? "#5FE39A" : "#FF8F8F";   // moderate
  return "#A9B4BC";                                           // low / neutral
}

// Convert live signals → SIGS section items
function signalsToSection(signals: SignalSnapshot[]): Section {
  const items: NotifierItem[] = signals.map((sig) => {
    const s: "pos" | "neg" | "neu" =
      sig.signal === "BUY" ? "pos" : sig.signal === "SELL" ? "neg" : "neu";
    const conf = parseFloat(sig.confidence || "0");
    const score = Math.round(
      (s === "pos" ? 1 : s === "neg" ? -1 : 0) * conf * 100
    );
    const price = sig.price
      ? parseFloat(sig.price).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
      : "—";
    const rsi = sig.rsi ? `RSI ${parseFloat(sig.rsi).toFixed(1)}` : "";
    return {
      m: 0,
      tag: sig.symbol,
      h: `${sig.signal} signal — $${price}${rsi ? " · " + rsi : ""}`,
      s,
      score,
    };
  });
  return {
    key: "signals",
    go: "SIGS",
    label: "Live Signals",
    tagged: "<GO>",
    items: items.length ? items : [{ m: 0, tag: "WAIT", h: "Waiting for live signal data…", s: "neu", score: 0 }],
    moreItems: [],
  };
}

// ── Sub-components ────────────────────────────────────────────────────────────

const C = {
  void: "#0A0C0E",
  panel: "#12161A",
  panelAlt: "#171D22",
  border: "#232B32",
  amber: "#FFB300",
  amberDim: "#8A5F00",
  green: "#00D964",
  red: "#FF4A4A",
  cyan: "#29D9E8",
  textPrimary: "#F1F4F6",
  textDim: "#A9B4BC",
  textFaint: "#8B96A0",
};

const MONO: React.CSSProperties = {
  fontFamily: "'JetBrains Mono','IBM Plex Mono',ui-monospace,monospace",
};

// Pulsing dot
const PulseDot: React.FC = () => (
  <span
    style={{
      width: 6,
      height: 6,
      borderRadius: "50%",
      background: C.red,
      display: "inline-block",
      flexShrink: 0,
      animation: "ntf-pulse 1.2s ease-in-out infinite",
    }}
  />
);

// Sentiment dot (larger, for modal rows)
const SentDot: React.FC<{ s: "pos" | "neg" | "neu" }> = ({ s }) => (
  <span
    style={{
      width: 8,
      height: 8,
      borderRadius: "50%",
      display: "inline-block",
      background: scoreColor(s),
      boxShadow: s !== "neu" ? `0 0 6px ${scoreColor(s)}` : "none",
      flexShrink: 0,
      marginTop: 3,
    }}
  />
);

// ── NotifierCard ──────────────────────────────────────────────────────────────

interface CardProps {
  section: Section;
  onClick: () => void;
}

const NotifierCard: React.FC<CardProps> = ({ section, onClick }) => {
  const pool = [...section.items, ...section.moreItems];
  const [idx, setIdx] = useState(0);
  const [hovered, setHovered] = useState(false);

  useEffect(() => {
    const id = setInterval(() => setIdx((i) => (i + 1) % pool.length), 4500);
    return () => clearInterval(id);
  }, [pool.length]);

  const item = pool[idx % pool.length];

  return (
    <div
      onClick={onClick}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      style={{
        ...MONO,
        width: 220,
        height: 112,
        background: C.panel,
        border: `1px solid ${hovered ? C.amber : C.amberDim}`,
        boxShadow: "0 4px 16px rgba(0,0,0,.5)",
        cursor: "pointer",
        display: "flex",
        flexDirection: "column",
        transform: hovered ? "translateY(-2px)" : "translateY(0)",
        transition: "transform .15s ease, border-color .15s ease",
        flexShrink: 0,
      }}
    >
      {/* Head */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 6,
          padding: "5px 8px",
          background: C.panelAlt,
          borderBottom: `1px solid ${C.border}`,
          fontSize: 9,
          letterSpacing: 0.5,
          color: C.amber,
          fontWeight: 700,
        }}
      >
        <PulseDot />
        {section.go}
        <span style={{ color: "#FFFFFF", fontWeight: 700, marginLeft: 4, letterSpacing: 0.5 }}>
          {section.tagged} {section.label}
        </span>
      </div>

      {/* Body */}
      <div
        style={{
          flex: 1,
          padding: "6px 8px 4px",
          fontSize: 10,
          lineHeight: 1.3,
          color: C.textPrimary,
          overflow: "hidden",
        }}
      >
        <span style={{ color: C.cyan, fontSize: 9, fontWeight: 700, marginRight: 5 }}>
          {item.tag}
        </span>
        {item.h}
        <br />
        <span style={{ fontWeight: 700, color: impactColor(item.score), fontSize: 10 }}>
          {item.score > 0 ? "+" : ""}
          {item.score}
        </span>
      </div>

      {/* Foot */}
      <div
        style={{
          padding: "3px 8px 5px",
          fontSize: 8.5,
          color: C.textFaint,
          letterSpacing: 0.5,
          borderTop: "1px solid #1A2027",
        }}
      >
        CLICK TO VIEW ALL ▸
      </div>
    </div>
  );
};

// ── DetailPanel ───────────────────────────────────────────────────────────────

interface DetailProps {
  item: NotifierItem;
  sectionLabel: string;
  onClose: () => void;
}

const DetailPanel: React.FC<DetailProps> = ({ item, sectionLabel, onClose }) => {
  const sentimentValue = (s: "pos" | "neg" | "neu") => (
    <span style={{ color: scoreColor(s), fontWeight: 600 }}>{sentimentLabel(s)}</span>
  );

  const impactValue = (score: number) => (
    <span style={{ color: impactColor(score), fontWeight: 700 }}>
      {score > 0 ? "+" : ""}{score} — {impactLabel(score)}
    </span>
  );

  return (
    <div
      style={{
        background: "#0D1013",
        borderBottom: "1px solid #1A2027",
        padding: "14px 12px 16px 92px",
        fontSize: 11.5,
        lineHeight: 1.6,
        color: C.textPrimary,
        ...MONO,
        animation: "ntf-fadeIn .15s ease",
      }}
    >
      {[
        ["Entity / Tag", <span style={{ color: C.textPrimary }}>{item.tag}</span>],
        ["Section",      <span style={{ color: C.textPrimary }}>{sectionLabel}</span>],
        ["Time",         <span style={{ color: C.textPrimary }}>{istTime(item.m)}</span>],
        ["Sentiment",    sentimentValue(item.s)],
        ["Impact Score", impactValue(item.score)],
      ].map(([label, value]) => (
        <div key={String(label)} style={{ display: "flex", gap: 8, marginBottom: 6 }}>
          <span style={{ color: C.textFaint, fontSize: 9.5, letterSpacing: 1, textTransform: "uppercase", width: 100, flexShrink: 0, paddingTop: 1 }}>
            {label}
          </span>
          <span style={{ flex: 1 }}>{value}</span>
        </div>
      ))}
      <div
        style={{
          marginTop: 10,
          paddingTop: 10,
          borderTop: `1px solid ${C.border}`,
          color: "#DCE2E7",
          fontSize: 11.5,
        }}
      >
        {item.description
          ? item.description
          : `"${item.h}" — this item is tagged as ${sentimentLabel(item.s).toLowerCase()} sentiment with an estimated impact score of ${item.score > 0 ? "+" : ""}${item.score} on ${item.tag}.`}
      </div>
      {item.url ? (
        <a
          href={item.url}
          target="_blank"
          rel="noopener noreferrer"
          style={{
            display: "inline-block",
            marginTop: 10,
            fontSize: 10,
            color: C.amber,
            border: `1px solid ${C.amberDim}`,
            padding: "4px 10px",
            background: "none",
            cursor: "pointer",
            letterSpacing: 0.5,
            fontFamily: "inherit",
            textDecoration: "none",
          }}
        >
          VIEW FULL ARTICLE ↗
        </a>
      ) : (
        <button
          onClick={onClose}
          style={{
            display: "inline-block",
            marginTop: 10,
            fontSize: 10,
            color: C.amber,
            border: `1px solid ${C.amberDim}`,
            padding: "4px 10px",
            background: "none",
            cursor: "pointer",
            letterSpacing: 0.5,
            fontFamily: "inherit",
          }}
        >
          CLOSE DETAIL ✕
        </button>
      )}
    </div>
  );
};


// ── Modal drawer ──────────────────────────────────────────────────────────────

interface ModalProps {
  section: Section | null;
  onClose: () => void;
}

const Modal: React.FC<ModalProps> = ({ section, onClose }) => {
  const [expandedIdx, setExpandedIdx] = useState<number | null>(null);

  // Reset expansion when section changes
  useEffect(() => setExpandedIdx(null), [section?.key]);

  // Close on Escape
  useEffect(() => {
    const handler = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [onClose]);

  if (!section) return null;

  const all = [...section.items, ...section.moreItems];

  return (
    <div
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(0,0,0,.6)",
        display: "flex",
        alignItems: "stretch",
        justifyContent: "flex-end",
        zIndex: 60,
        ...MONO,
      }}
    >
      <div
        style={{
          width: 360,
          maxWidth: "88vw",
          height: "100vh",
          background: C.panel,
          borderLeft: `1px solid ${C.amberDim}`,
          display: "flex",
          flexDirection: "column",
          boxShadow: "-8px 0 28px rgba(0,0,0,.55)",
          animation: "ntf-slideIn .18s ease",
        }}
      >
        {/* Header */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            padding: "12px 16px",
            background: C.panelAlt,
            borderBottom: `1px solid ${C.border}`,
          }}
        >
          <span style={{ fontSize: 13, fontWeight: 700, letterSpacing: 1.5, color: C.amber }}>
            {section.go}
            <span style={{ color: C.textFaint, fontWeight: 400, marginLeft: 4, letterSpacing: 0.5 }}>
              {section.tagged} {section.label} — All Trending
            </span>
          </span>
          <button
            onClick={onClose}
            style={{
              background: "none",
              border: `1px solid ${C.border}`,
              color: C.textDim,
              fontFamily: "inherit",
              fontSize: 11,
              padding: "4px 10px",
              cursor: "pointer",
            }}
            onMouseEnter={(e) => {
              (e.target as HTMLButtonElement).style.color = C.red;
              (e.target as HTMLButtonElement).style.borderColor = C.red;
            }}
            onMouseLeave={(e) => {
              (e.target as HTMLButtonElement).style.color = C.textDim;
              (e.target as HTMLButtonElement).style.borderColor = C.border;
            }}
          >
            CLOSE ✕
          </button>
        </div>

        {/* Sub-header */}
        <div
          style={{
            padding: "8px 16px",
            fontSize: 10,
            color: C.textFaint,
            letterSpacing: 0.5,
            borderBottom: `1px solid ${C.border}`,
          }}
        >
          {all.length} ITEMS · SORTED BY MOST RECENT · CLICK A HEADLINE FOR DETAILS
        </div>

        {/* Rows */}
        <div style={{ overflowY: "auto", flex: 1 }}>
          {all.map((item, idx) => (
            <React.Fragment key={idx}>
              <div
                onClick={() =>
                  setExpandedIdx(expandedIdx === idx ? null : idx)
                }
                style={{
                  display: "grid",
                  gridTemplateColumns: "74px 14px 1fr 40px",
                  alignItems: "start",
                  gap: 8,
                  padding: "9px 12px",
                  borderBottom: "1px solid #1A2027",
                  fontSize: 12,
                  cursor: "pointer",
                  background: expandedIdx === idx ? "#161B20" : "transparent",
                  transition: "background .12s ease",
                }}
                onMouseEnter={(e) =>
                  (e.currentTarget.style.background = "#161B20")
                }
                onMouseLeave={(e) =>
                  (e.currentTarget.style.background =
                    expandedIdx === idx ? "#161B20" : "transparent")
                }
              >
                <div style={{ color: C.textFaint, fontSize: 10.5, paddingTop: 2 }}>
                  {istTime(item.m)}
                </div>
                <div style={{ paddingTop: 3 }}>
                  <SentDot s={item.s} />
                </div>
                <div style={{ color: C.textPrimary, lineHeight: 1.4 }}>
                  <span style={{ color: C.cyan, fontSize: 10, fontWeight: 700, marginRight: 6, letterSpacing: 0.5 }}>
                    {item.tag}
                  </span>
                  {item.h}
                </div>
                <div
                  style={{
                    textAlign: "right",
                    fontSize: 11,
                    fontWeight: 700,
                    paddingTop: 2,
                    color: impactColor(item.score),
                  }}
                >
                  {item.score > 0 ? "+" : ""}
                  {item.score}
                </div>
              </div>

              {expandedIdx === idx && (
                <DetailPanel
                  item={item}
                  sectionLabel={section.label}
                  onClose={() => setExpandedIdx(null)}
                />
              )}
            </React.Fragment>
          ))}
        </div>
      </div>
    </div>
  );
};

// ── Main export ───────────────────────────────────────────────────────────────

export const NotifierGrid: React.FC = () => {
  const liveSignals = useSignalsStore((s) => s.signals);
  const [openSectionKey, setOpenSectionKey] = useState<string | null>(null);

  const newsFeed = useNewsData("news");
  const oilFeed = useNewsData("oil");
  const commoditiesFeed = useNewsData("commodities");
  const indicesFeed = useNewsData("indices");
  const cryptoFeed = useNewsData("crypto");

  const sigSection = signalsToSection(liveSignals);

  const getSectionData = useCallback((staticSec: Section) => {
    let feed;
    if (staticSec.key === "news") feed = newsFeed;
    else if (staticSec.key === "oil") feed = oilFeed;
    else if (staticSec.key === "commodities") feed = commoditiesFeed;
    else if (staticSec.key === "indices") feed = indicesFeed;
    else if (staticSec.key === "crypto") feed = cryptoFeed;

    if (feed && feed.live && feed.items.length > 0) {
      const items = feed.items.slice(0, 6);
      const moreItems = feed.items.slice(6);
      return {
        ...staticSec,
        tagged: "LIVE",
        items,
        moreItems,
      };
    }
    return staticSec;
  }, [newsFeed, oilFeed, commoditiesFeed, indicesFeed, cryptoFeed]);

  const newsSection = getSectionData(STATIC_SECTIONS.find(s => s.key === "news")!);
  const oilSection = getSectionData(STATIC_SECTIONS.find(s => s.key === "oil")!);
  const commoditiesSection = getSectionData(STATIC_SECTIONS.find(s => s.key === "commodities")!);
  const indicesSection = getSectionData(STATIC_SECTIONS.find(s => s.key === "indices")!);
  const cryptoSection = getSectionData(STATIC_SECTIONS.find(s => s.key === "crypto")!);

  const allSections: Section[] = [
    sigSection,
    newsSection,
    oilSection,
    commoditiesSection,
    indicesSection,
    cryptoSection,
  ];

  const handleOpen = useCallback((key: string) => {
    setOpenSectionKey(key);
  }, []);

  const handleClose = useCallback(() => {
    setOpenSectionKey(null);
  }, []);

  const openSection = openSectionKey
    ? allSections.find((s) => s.key === openSectionKey) ?? null
    : null;

  return (
    <>
      {/* Keyframe injection */}
      <style>{`
        @keyframes ntf-pulse { 0%,100%{opacity:1;} 50%{opacity:.25;} }
        @keyframes ntf-slideIn { from{transform:translateX(24px);opacity:.4;} to{transform:translateX(0);opacity:1;} }
        @keyframes ntf-fadeIn  { from{opacity:0;} to{opacity:1;} }
      `}</style>

      {/* Fixed right-side card stack */}
      <div
        style={{
          position: "fixed",
          top: "50%",
          right: 16,
          transform: "translateY(-50%)",
          display: "flex",
          flexDirection: "column",
          gap: 8,
          zIndex: 30,
        }}
      >
        {allSections.map((sec) => (
          <NotifierCard
            key={sec.key}
            section={sec}
            onClick={() => handleOpen(sec.key)}
          />
        ))}
      </div>

      {/* Drawer modal */}
      {openSection && <Modal section={openSection} onClose={handleClose} />}
    </>
  );
};
