/**
 * WorldMap
 * Redesigned premium interactive choropleth world map using react-simple-maps.
 * Color intensity represents the net geo-intelligence impact score per country.
 * Dynamic animated trade corridor flows connect global financial centers.
 * Left sidebar enables search and fly-to panning focusing.
 */
import React, { useState, useMemo, useCallback } from "react";
import {
  ComposableMap,
  Geographies,
  Geography,
  ZoomableGroup,
  Line,
} from "react-simple-maps";
import { scaleLinear } from "d3-scale";
import { CountryDrawer } from "./CountryDrawer";
import { useGeoData, type CountryInfo } from "../hooks/useGeoData";

const GEO_URL = "https://cdn.jsdelivr.net/npm/world-atlas@2/countries-110m.json";

// ISO numeric to alpha-2 mapping (top 75 countries by GDP/trade relevance)
const NUMERIC_TO_ISO: Record<string, string> = {
  "840": "US", "826": "GB", "276": "DE", "392": "JP", "156": "CN",
  "356": "IN", "250": "FR", "036": "AU", "124": "CA", "410": "KR",
  "344": "HK", "702": "SG", "076": "BR", "484": "MX", "682": "SA",
  "710": "ZA", "643": "RU", "158": "TW", "458": "MY", "360": "ID",
  "380": "IT", "724": "ES", "528": "NL", "756": "CH", "752": "SE",
  "578": "NO", "208": "DK", "246": "FI", "040": "AT", "056": "BE",
  "620": "PT", "300": "GR", "616": "PL", "203": "CZ", "348": "HU",
  "642": "RO", "764": "TH", "704": "VN", "608": "PH", "050": "BD",
  "566": "NG", "818": "EG", "012": "DZ", "504": "MA", "404": "KE",
  "834": "TZ", "288": "GH", "024": "AO", "716": "ZW", "426": "LS",
  "792": "TR", "368": "IQ", "364": "IR", "784": "AE",
  "634": "QA", "414": "KW", "512": "OM", "586": "PK", "144": "LK",
  "104": "MM", "116": "KH", "418": "LA", "064": "BT", "524": "NP",
  "032": "AR", "152": "CL", "170": "CO", "604": "PE", "858": "UY",
  "068": "BO", "218": "EC", "600": "PY", "862": "VE", "530": "AN",
  "554": "NZ", "598": "PG", "242": "FJ",
};

type Layer = "all" | "equities" | "commodities" | "crypto";

const LAYER_BUTTONS: { key: Layer; label: string }[] = [
  { key: "all",         label: "All Channels" },
  { key: "equities",    label: "Equities" },
  { key: "commodities", label: "Commodities" },
  { key: "crypto",      label: "Digital Assets" },
];

export const WorldMap: React.FC = () => {
  const [window, setWindow]         = useState<1 | 4 | 24>(1);
  const [layer, setLayer]           = useState<Layer>("all");

  // Pass active window to make hooks query reactive
  const {
    countryImpact, countries, indices, commodities, loading,
    fetchCountryNews, fetchCountryIndex, fetchCountryFlows,
  } = useGeoData(window);

  const [selected, setSelected]     = useState<CountryInfo | null>(null);
  const [hovered, setHovered]       = useState<string | null>(null);
  const [tooltipPos, setTooltipPos] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [searchQuery, setSearchQuery] = useState("");
  const [sidebarTab, setSidebarTab]   = useState<"drivers" | "all">("drivers");

  // Controlled zoom & pan state
  const [zoom, setZoom]             = useState(1.1);
  const [center, setCenter]         = useState<[number, number]>([12, 10]);

  // Zoom handlers
  const handleZoomIn = () => setZoom((z) => Math.min(z * 1.4, 8));
  const handleZoomOut = () => setZoom((z) => Math.max(z / 1.4, 0.8));
  const handleReset = () => {
    setZoom(1.1);
    setCenter([12, 10]);
  };

  // Panning & Focusing on a selected country
  const focusOnCountry = useCallback((c: CountryInfo) => {
    setCenter([c.longitude, c.latitude]);
    setZoom(3.2);
    setSelected(c);
  }, []);

  // Build impact lookup: iso_code -> net_score
  const impactMap = useMemo(() => {
    const map: Record<string, number> = {};
    for (const row of countryImpact) {
      map[row.iso_code] = row.net_score;
    }
    return map;
  }, [countryImpact]);

  // Build country info lookup: iso_code -> CountryInfo
  const countryMap = useMemo(() => {
    const map: Record<string, CountryInfo> = {};
    for (const c of countries) {
      map[c.iso_code] = c;
    }
    return map;
  }, [countries]);

  // Premium, luxury sentiment color scale
  const colorScale = useMemo(
    () =>
      scaleLinear<string>()
        .domain([-50, -12, 0, 12, 50])
        .range(["#7f1d1d", "#f43f5e", "#1e293b", "#10b981", "#064e3b"])
        .clamp(true),
    []
  );

  const getFillColor = useCallback(
    (numericId: string): string => {
      const iso = NUMERIC_TO_ISO[numericId];
      if (!iso) return "#0f172a";
      const score = impactMap[iso];
      if (score == null) return "#0f172a";
      return colorScale(score);
    },
    [impactMap, colorScale]
  );

  const handleMouseMove = (e: React.MouseEvent) => {
    setTooltipPos({ x: e.clientX, y: e.clientY });
  };

  const handleCountryClick = (numericId: string) => {
    const iso = NUMERIC_TO_ISO[numericId];
    if (!iso) return;
    const info = countryMap[iso];
    if (info) {
      setSelected(info);
    }
  };

  const handleMouseEnter = (numericId: string) => {
    const iso = NUMERIC_TO_ISO[numericId];
    if (iso) setHovered(iso);
  };


  // Connected flow corridors to show global market relationships
  const TRADE_FLOWS = useMemo(() => [
    { from: [-74.006, 40.7128] as [number, number], to: [-0.1278, 51.5074] as [number, number], delay: "0s" },   // NYC -> London
    { from: [-0.1278, 51.5074] as [number, number], to: [8.6821, 50.1109] as [number, number], delay: "0.5s" },  // London -> Frankfurt
    { from: [8.6821, 50.1109] as [number, number], to: [72.8777, 19.076] as [number, number], delay: "1.2s" },   // Frankfurt -> Mumbai
    { from: [72.8777, 19.076] as [number, number], to: [121.4737, 31.2304] as [number, number], delay: "1.8s" },  // Mumbai -> Shanghai
    { from: [121.4737, 31.2304] as [number, number], to: [139.6917, 35.6895] as [number, number], delay: "2.3s" }, // Shanghai -> Tokyo
    { from: [139.6917, 35.6895] as [number, number], to: [151.2093, -33.8688] as [number, number], delay: "2.8s" } // Tokyo -> Sydney
  ], []);

  // Ticker elements compiled from indices & commodities
  const tickerItems = useMemo(() => {
    const list = [];
    for (const idx of indices) {
      list.push({
        key: `idx-${idx.ticker}`,
        type: "Index",
        name: idx.name,
        ticker: idx.ticker,
        value: idx.current_value,
        change: idx.change_pct,
      });
    }
    for (const c of commodities) {
      list.push({
        key: `com-${c.ticker}`,
        type: "Comm",
        name: c.name,
        ticker: c.ticker,
        value: c.price,
        change: c.change_pct,
      });
    }
    // Repeat the array to allow infinite scrolling ticker effect
    return [...list, ...list];
  }, [indices, commodities]);

  // Sidebar filtering based on search
  const filteredCountries = useMemo(() => {
    return countries.filter(c =>
      c.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      c.iso_code.toLowerCase().includes(searchQuery.toLowerCase())
    );
  }, [countries, searchQuery]);

  // Drivers sorted by absolute impact score descending (always including India)
  const sentimentDrivers = useMemo(() => {
    return [...countries]
      .filter(c => {
        if (c.iso_code === "IN") return true;
        const score = impactMap[c.iso_code];
        return score !== undefined && score !== 0;
      })
      .sort((a, b) => {
        const scoreA = Math.abs(impactMap[a.iso_code] ?? 0);
        const scoreB = Math.abs(impactMap[b.iso_code] ?? 0);
        return scoreB - scoreA;
      });
  }, [countries, impactMap]);

  return (
    <div style={{ display: "flex", flexDirection: "column", width: "100%", height: "100%", gap: 16 }}>
      
      {/* Dynamic styles block for modern luxury SaaS aesthetic */}
      <style>{`
        .glass-panel {
          background: rgba(13, 17, 28, 0.45);
          backdrop-filter: blur(20px);
          -webkit-backdrop-filter: blur(20px);
          border: 1px solid rgba(255, 255, 255, 0.06);
          border-radius: 14px;
        }
        .premium-scroll::-webkit-scrollbar {
          width: 4px;
          height: 4px;
        }
        .premium-scroll::-webkit-scrollbar-thumb {
          background: rgba(255, 255, 255, 0.12);
          border-radius: 2px;
        }
        .premium-scroll::-webkit-scrollbar-track {
          background: transparent;
        }
        .search-input {
          background: rgba(255, 255, 255, 0.03);
          border: 1px solid rgba(255, 255, 255, 0.08);
          color: #f8fafc;
          padding: 8px 12px;
          border-radius: 8px;
          font-size: 13px;
          outline: none;
          transition: all 0.2s ease;
          width: 100%;
        }
        .search-input:focus {
          border-color: rgba(59, 130, 246, 0.5);
          background: rgba(255, 255, 255, 0.05);
          box-shadow: 0 0 10px rgba(59, 130, 246, 0.15);
        }
        .sidebar-item {
          display: flex;
          align-items: center;
          justify-content: space-between;
          padding: 10px 12px;
          border-radius: 8px;
          cursor: pointer;
          transition: all 0.15s ease;
          border: 1px solid transparent;
        }
        .sidebar-item:hover {
          background: rgba(255, 255, 255, 0.04);
          border-color: rgba(255, 255, 255, 0.05);
        }
        .sidebar-tab-btn {
          flex: 1;
          background: transparent;
          border: none;
          padding: 8px 0;
          color: #64748b;
          font-size: 12px;
          font-weight: 700;
          cursor: pointer;
          transition: all 0.2s ease;
          border-bottom: 2px solid transparent;
          text-transform: uppercase;
          letter-spacing: 0.5px;
        }
        .sidebar-tab-btn.active {
          color: #38bdf8;
          border-bottom-color: #38bdf8;
        }
        .pill-control {
          background: rgba(13, 17, 28, 0.6);
          border: 1px solid rgba(255, 255, 255, 0.08);
          border-radius: 9999px;
          padding: 4px;
          display: inline-flex;
          gap: 2px;
          backdrop-filter: blur(10px);
        }
        .pill-btn {
          border: none;
          background: transparent;
          color: #94a3b8;
          font-size: 11px;
          font-weight: 700;
          padding: 5px 12px;
          border-radius: 9999px;
          cursor: pointer;
          transition: all 0.2s ease;
        }
        .pill-btn:hover {
          color: #f8fafc;
        }
        .pill-btn.active {
          background: rgba(56, 189, 248, 0.12);
          color: #38bdf8;
          box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.1);
          border: 1px solid rgba(56, 189, 248, 0.2);
          padding: 4px 11px; /* accounts for border */
        }
        .zoom-btn {
          width: 32px;
          height: 32px;
          border-radius: 50%;
          border: 1px solid rgba(255, 255, 255, 0.08);
          background: rgba(13, 17, 28, 0.7);
          color: #94a3b8;
          display: flex;
          align-items: center;
          justify-content: center;
          cursor: pointer;
          font-size: 15px;
          transition: all 0.15s ease;
          backdrop-filter: blur(8px);
        }
        .zoom-btn:hover {
          color: #38bdf8;
          border-color: rgba(56, 189, 248, 0.4);
          background: rgba(13, 17, 28, 0.9);
          transform: scale(1.05);
        }
        .trade-flow-bg {
          stroke: rgba(56, 189, 248, 0.1);
          stroke-linecap: round;
          pointer-events: none;
        }
        .trade-flow-active {
          stroke-linecap: round;
          pointer-events: none;
          stroke-dasharray: 6 18;
          animation: flowDash 4s linear infinite;
        }
        @keyframes flowDash {
          to {
            stroke-dashoffset: -80;
          }
        }
        .pulsing-hub-ring {
          animation: pulseRing 3s cubic-bezier(0.215, 0.61, 0.355, 1) infinite;
          transform-origin: center;
        }
        @keyframes pulseRing {
          0% {
            transform: scale(0.6);
            opacity: 1;
          }
          100% {
            transform: scale(2.2);
            opacity: 0;
          }
        }
        .marquee-container {
          width: 100%;
          overflow: hidden;
          background: rgba(13, 17, 28, 0.4);
          border: 1px solid rgba(255, 255, 255, 0.05);
          border-radius: 10px;
          padding: 8px 0;
          backdrop-filter: blur(8px);
        }
        .marquee-track {
          display: flex;
          gap: 16px;
          width: max-content;
          animation: marqueeRun 40s linear infinite;
        }
        .marquee-track:hover {
          animation-play-state: paused;
        }
        @keyframes marqueeRun {
          0% { transform: translate3d(0, 0, 0); }
          100% { transform: translate3d(-50%, 0, 0); }
        }
        .ticker-card-mini {
          display: flex;
          align-items: center;
          gap: 8px;
          background: rgba(255, 255, 255, 0.02);
          border: 1px solid rgba(255, 255, 255, 0.06);
          border-radius: 6px;
          padding: 4px 10px;
          font-size: 11px;
        }
      `}</style>

      {/* Map + Sidebar Layout Grid */}
      <div style={{ display: "grid", gridTemplateColumns: "280px 1fr", gap: 16, flex: 1, minHeight: 480 }}>
        
        {/* Left Interactive Sidebar */}
        <div className="glass-panel" style={{ padding: 16, display: "flex", flexDirection: "column", gap: 14 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <span style={{ fontSize: 13, fontWeight: 800, color: "#f8fafc", letterSpacing: "-0.2px" }}>
              Geopolitical Intelligence
            </span>
            <span style={{ fontSize: 10.5, color: "#64748b" }}>
              Click to fly to country details
            </span>
          </div>

          <input
            type="text"
            className="search-input"
            placeholder="Search country (e.g. India, Japan)..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />

          <div style={{ display: "flex", borderBottom: "1px solid rgba(255, 255, 255, 0.06)" }}>
            <button
              className={`sidebar-tab-btn ${sidebarTab === "drivers" ? "active" : ""}`}
              onClick={() => setSidebarTab("drivers")}
            >
              Drivers
            </button>
            <button
              className={`sidebar-tab-btn ${sidebarTab === "all" ? "active" : ""}`}
              onClick={() => setSidebarTab("all")}
            >
              All ({filteredCountries.length})
            </button>
          </div>

          {/* List panel */}
          <div className="premium-scroll" style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: 6 }}>
            {sidebarTab === "drivers" ? (
              sentimentDrivers.length === 0 ? (
                <div style={{ padding: "30px 0", color: "#64748b", fontSize: 12, textAlign: "center" }}>
                  No active sentiment alerts.
                </div>
              ) : (
                sentimentDrivers.map(c => {
                  const score = impactMap[c.iso_code] ?? 0;
                  const isPos = score > 0;
                  const isNeg = score < 0;
                  const scoreBg = isPos 
                    ? "rgba(16, 185, 129, 0.12)" 
                    : isNeg 
                      ? "rgba(244, 63, 94, 0.12)" 
                      : "rgba(100, 116, 139, 0.12)";
                  const scoreColor = isPos 
                    ? "#10b981" 
                    : isNeg 
                      ? "#f43f5e" 
                      : "#94a3b8";
                  const scoreBorder = isPos 
                    ? "rgba(16, 185, 129, 0.2)" 
                    : isNeg 
                      ? "rgba(244, 63, 94, 0.2)" 
                      : "rgba(100, 116, 139, 0.2)";
                  return (
                    <div
                      key={c.iso_code}
                      className="sidebar-item"
                      onClick={() => focusOnCountry(c)}
                    >
                      <div style={{ display: "flex", flexDirection: "column" }}>
                        <span style={{ fontSize: 12.5, fontWeight: 700, color: "#f1f5f9" }}>{c.name}</span>
                        <span style={{ fontSize: 10, color: "#64748b" }}>
                          {c.primary_index_ticker} · {c.articles_1h} articles
                        </span>
                      </div>
                      <span style={{
                        fontSize: 11,
                        fontFamily: "monospace",
                        fontWeight: 700,
                        padding: "2px 6px",
                        borderRadius: 4,
                        background: scoreBg,
                        color: scoreColor,
                        border: `1px solid ${scoreBorder}`
                      }}>
                        {isPos ? "+" : ""}{score.toFixed(1)}
                      </span>
                    </div>
                  );
                })
              )
            ) : (
              filteredCountries.map(c => {
                const score = impactMap[c.iso_code];
                const indexChange = c.change_pct;
                return (
                  <div
                    key={c.iso_code}
                    className="sidebar-item"
                    onClick={() => focusOnCountry(c)}
                  >
                    <div style={{ display: "flex", flexDirection: "column" }}>
                      <span style={{ fontSize: 12.5, fontWeight: 700, color: "#f1f5f9" }}>{c.name}</span>
                      <span style={{ fontSize: 10, color: "#64748b" }}>
                        {c.region}
                      </span>
                    </div>
                    {score != null ? (
                      <span style={{
                        fontSize: 10.5,
                        fontFamily: "monospace",
                        fontWeight: 700,
                        color: score > 0 ? "#10b981" : score < 0 ? "#f43f5e" : "#64748b"
                      }}>
                        {score > 0 ? "+" : ""}{score.toFixed(1)}
                      </span>
                    ) : indexChange != null ? (
                      <span style={{
                        fontSize: 10.5,
                        fontFamily: "monospace",
                        fontWeight: 700,
                        color: indexChange >= 0 ? "#10b981" : "#f43f5e"
                      }}>
                        {indexChange >= 0 ? "▲" : "▼"} {Math.abs(indexChange).toFixed(1)}%
                      </span>
                    ) : (
                      <span style={{ fontSize: 11, color: "#475569" }}>—</span>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Map Visualization Viewport */}
        <div
          onMouseMove={handleMouseMove}
          className="glass-panel"
          style={{
            position: "relative",
            overflow: "hidden",
            background: "radial-gradient(circle at 50% 50%, #0d1527 0%, #020408 100%)"
          }}
        >
          {/* Dashboard HUD Controllers (Floating) */}
          <div style={{
            position: "absolute",
            top: 14,
            left: 14,
            display: "flex",
            gap: 10,
            zIndex: 10,
            pointerEvents: "auto"
          }}>
            {/* Layer channels */}
            <div className="pill-control">
              {LAYER_BUTTONS.map((btn) => (
                <button
                  key={btn.key}
                  className={`pill-btn ${layer === btn.key ? "active" : ""}`}
                  onClick={() => setLayer(btn.key)}
                >
                  {btn.label}
                </button>
              ))}
            </div>

            {/* Time Window hours */}
            <div className="pill-control">
              {([1, 4, 24] as const).map((h) => (
                <button
                  key={h}
                  className={`pill-btn ${window === h ? "active" : ""}`}
                  onClick={() => setWindow(h)}
                >
                  {h}H Live
                </button>
              ))}
            </div>
          </div>

          {/* Loading details overlay */}
          {loading && (
            <div style={{
              position: "absolute",
              top: 16,
              right: 16,
              fontSize: 11,
              color: "#38bdf8",
              background: "rgba(56, 189, 248, 0.08)",
              border: "1px solid rgba(56, 189, 248, 0.2)",
              padding: "4px 10px",
              borderRadius: 6,
              zIndex: 10,
              display: "flex",
              alignItems: "center",
              gap: 6
            }}>
              <span style={{
                width: 6, height: 6, borderRadius: "50%", background: "#38bdf8",
                animation: "pulse 1.5s infinite"
              }} />
              Synthesizing feeds...
            </div>
          )}

          {/* Map Canvas */}
          <ComposableMap
            projection="geoNaturalEarth1"
            projectionConfig={{ scale: 155 }}
            width={800}
            height={460}
            style={{ width: "100%", height: "100%", display: "block" }}
          >
            {/* Soft Glow filters definitions */}
            <defs>
              <filter id="premium-glow-selected" x="-20%" y="-20%" width="140%" height="140%">
                <feGaussianBlur stdDeviation="3" result="blur" />
                <feComponentTransfer in="blur" result="glow">
                  <feFuncA type="linear" slope="0.75" />
                </feComponentTransfer>
                <feMerge>
                  <feMergeNode in="glow" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
              <filter id="premium-glow-hover" x="-20%" y="-20%" width="140%" height="140%">
                <feGaussianBlur stdDeviation="2" result="blur" />
                <feMerge>
                  <feMergeNode in="blur" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
            </defs>

            <ZoomableGroup
              zoom={zoom}
              center={center}
              onMoveEnd={(position: { zoom: number; center: [number, number] }) => {
                setZoom(position.zoom);
                setCenter(position.center);
              }}
              minZoom={0.7}
              maxZoom={8}
            >
              <Geographies geography={GEO_URL}>
                {({ geographies }: { geographies: any[] }) =>
                  geographies.map((geo: any) => {
                    const numId = geo.id as string;
                    const iso   = NUMERIC_TO_ISO[numId];
                    const fill  = getFillColor(numId);
                    const isHovered  = hovered === iso;
                    const isSelected = selected?.iso_code === iso;
                    const score = iso ? impactMap[iso] : null;

                    // Compute clean glowing stroke borders
                    const strokeColor = isSelected
                      ? "#38bdf8"
                      : (isHovered
                          ? (score != null ? (score > 0 ? "#34d399" : score < 0 ? "#fb7185" : "#38bdf8") : "#38bdf8")
                          : "rgba(255,255,255,0.06)");

                    return (
                      <Geography
                        key={geo.rsmKey}
                        geography={geo}
                        fill={fill}
                        stroke={strokeColor}
                        strokeWidth={isSelected ? 1.6 : (isHovered ? 1.1 : 0.4)}
                        filter={isSelected ? "url(#premium-glow-selected)" : (isHovered ? "url(#premium-glow-hover)" : undefined)}
                        style={{
                          default: {
                            outline: "none",
                            // Fade non-hovered elements for premium focus effect
                            opacity: hovered ? (isHovered ? 1.0 : 0.35) : 1.0,
                            transition: "opacity 0.2s ease, stroke 0.2s ease, fill 0.2s ease",
                          },
                          hover: { outline: "none", cursor: iso ? "pointer" : "default" },
                          pressed: { outline: "none" },
                        }}
                        onMouseEnter={() => handleMouseEnter(numId)}
                        onMouseLeave={() => setHovered(null)}
                        onClick={() => handleCountryClick(numId)}
                      />
                    );
                  })
                }
              </Geographies>

              {/* Animated Geodesic Corridor Connections */}
              {TRADE_FLOWS.map((flow, index) => (
                <g key={`flow-${index}`}>
                  {/* Background link line */}
                  <Line
                    from={flow.from}
                    to={flow.to}
                    stroke="rgba(56, 189, 248, 0.08)"
                    strokeWidth={1}
                    className="trade-flow-bg"
                  />
                  {/* Animated dash line */}
                  <Line
                    from={flow.from}
                    to={flow.to}
                    stroke="rgba(56, 189, 248, 0.45)"
                    strokeWidth={1.2}
                    className="trade-flow-active"
                    style={{ animationDelay: flow.delay }}
                  />
                </g>
              ))}

            </ZoomableGroup>
          </ComposableMap>

          {/* Sleek Horizontal Gradient Legend */}
          <div style={{
            position: "absolute",
            bottom: 16,
            left: 16,
            background: "rgba(13, 17, 28, 0.7)",
            border: "1px solid rgba(255, 255, 255, 0.06)",
            padding: "8px 12px",
            borderRadius: 8,
            backdropFilter: "blur(8px)",
            display: "flex",
            flexDirection: "column",
            gap: 5,
            pointerEvents: "none",
            zIndex: 5
          }}>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: 9, color: "#64748b", fontWeight: 700, textTransform: "uppercase" }}>
              <span>Bearish Alert</span>
              <span>Neutral</span>
              <span>Bullish Flow</span>
            </div>
            <div style={{
              width: 140,
              height: 5,
              borderRadius: 2.5,
              background: "linear-gradient(90deg, #f43f5e 0%, #1e293b 50%, #10b981 100%)",
            }} />
          </div>

          {/* Floating Zoom Controls */}
          <div style={{
            position: "absolute",
            bottom: 16,
            right: 16,
            display: "flex",
            flexDirection: "column",
            gap: 6,
            zIndex: 5,
          }}>
            <button className="zoom-btn" onClick={handleZoomIn} title="Zoom In">+</button>
            <button className="zoom-btn" onClick={handleZoomOut} title="Zoom Out">-</button>
            <button className="zoom-btn" onClick={handleReset} title="Reset View">↺</button>
          </div>
        </div>
      </div>

      {/* Infinite Scrolling Ticker Tape (Premium Bottom Marquee) */}
      <div className="marquee-container">
        <div className="marquee-track">
          {tickerItems.map((item, idx) => {
            const isPositive = (item.change ?? 0) >= 0;
            return (
              <div key={`${item.key}-${idx}`} className="ticker-card-mini">
                <span style={{ color: item.type === "Comm" ? "#fb923c" : "#38bdf8", fontSize: 9, fontWeight: 700, textTransform: "uppercase" }}>
                  {item.type}
                </span>
                <span style={{ color: "#f1f5f9", fontWeight: 700 }}>{item.name}</span>
                <span style={{ color: "#94a3b8", fontFamily: "monospace" }}>
                  {item.value?.toLocaleString(undefined, {
                    minimumFractionDigits: item.type === "Comm" ? 2 : 0,
                    maximumFractionDigits: item.type === "Comm" ? 2 : 0
                  }) ?? "—"}
                </span>
                {item.change != null && (
                  <span style={{
                    color: isPositive ? "#10b981" : "#f43f5e",
                    fontWeight: 700,
                    fontFamily: "monospace",
                    display: "flex",
                    alignItems: "center",
                    gap: 2
                  }}>
                    {isPositive ? "▲" : "▼"}{Math.abs(item.change).toFixed(2)}%
                  </span>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Floating Glassmorphic Tooltip */}
      {hovered && (
        <div
          style={{
            position: "fixed",
            left: tooltipPos.x + 16,
            top: tooltipPos.y - 12,
            background: "rgba(10, 14, 26, 0.88)",
            border: "1px solid rgba(255, 255, 255, 0.1)",
            borderRadius: 12,
            padding: "12px 14px",
            zIndex: 1000,
            pointerEvents: "none",
            boxShadow: "0 10px 30px rgba(0, 0, 0, 0.6)",
            backdropFilter: "blur(12px)",
            WebkitBackdropFilter: "blur(12px)",
            width: 230,
            display: "flex",
            flexDirection: "column",
            gap: 6
          }}
        >
          {(() => {
            const info = countryMap[hovered];
            const score = impactMap[hovered];
            const isPos = score != null && score > 0;
            const isNeg = score != null && score < 0;
            return (
              <>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span style={{ fontSize: 13, fontWeight: 800, color: "#f8fafc" }}>
                    {info?.name ?? hovered}
                  </span>
                  <span style={{ fontSize: 9.5, color: "#64748b", textTransform: "uppercase", fontWeight: 700 }}>
                    {info?.region ?? "Global"}
                  </span>
                </div>

                {info?.current_value && (
                  <div style={{
                    background: "rgba(255,255,255,0.02)",
                    border: "1px solid rgba(255,255,255,0.05)",
                    borderRadius: 6,
                    padding: "6px 8px",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center"
                  }}>
                    <span style={{ fontSize: 10, color: "#94a3b8", fontWeight: 600 }}>
                      {info.primary_index_ticker}
                    </span>
                    <span style={{ fontSize: 11, fontWeight: 700, fontFamily: "monospace", color: "#f1f5f9" }}>
                      {info.current_value.toLocaleString(undefined, { maximumFractionDigits: 1 })}
                      {" "}
                      <span style={{ color: (info.change_pct ?? 0) >= 0 ? "#10b981" : "#f43f5e", marginLeft: 4 }}>
                        {(info.change_pct ?? 0) >= 0 ? "▲" : "▼"}{Math.abs(info.change_pct ?? 0).toFixed(2)}%
                      </span>
                    </span>
                  </div>
                )}

                {score != null && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10.5 }}>
                      <span style={{ color: "#64748b", fontWeight: 600 }}>Intel Score</span>
                      <span style={{
                        fontFamily: "monospace",
                        fontWeight: 700,
                        color: isPos ? "#10b981" : isNeg ? "#f43f5e" : "#64748b"
                      }}>
                        {score > 0 ? "+" : ""}{score.toFixed(1)}
                      </span>
                    </div>
                    {/* Score fill indicator bar */}
                    <div style={{ height: 4, background: "rgba(255,255,255,0.06)", borderRadius: 2, overflow: "hidden" }}>
                      <div style={{
                        height: "100%",
                        width: `${Math.min(Math.max((score + 40) * 1.25, 5), 100)}%`,
                        background: isPos ? "#10b981" : isNeg ? "#f43f5e" : "#475569"
                      }} />
                    </div>
                    <span style={{ fontSize: 9, color: "#475569", marginTop: 1 }}>
                      Parsed from {info?.articles_1h ?? 0} news reports (1H)
                    </span>
                  </div>
                )}
                <div style={{ fontSize: 8.5, color: "#38bdf8", borderTop: "1px solid rgba(255,255,255,0.05)", paddingTop: 4, marginTop: 2, textAlign: "right" }}>
                  Click country to drill down →
                </div>
              </>
            );
          })()}
        </div>
      )}

      {/* Slide-out details drawer overlay */}
      <CountryDrawer
        country={selected}
        onClose={() => setSelected(null)}
        fetchNews={fetchCountryNews}
        fetchIndex={fetchCountryIndex}
        fetchFlows={fetchCountryFlows}
      />
    </div>
  );
};
