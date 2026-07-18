/**
 * PriceChart
 * Unified TradingView-style financial charting terminal.
 * Uses lightweight-charts (Official TradingView open source engine) for price and indicators.
 * Synchronizes visible timescale range in lockstep for price and indicator panes.
 * Indicator tab selector enables toggling between RSI, MACD, and ATR (Volatility).
 */
import React, { useEffect, useRef, useState, useMemo } from "react";
import { createChart, ColorType, LineStyle, CrosshairMode } from "lightweight-charts";
import type { SignalRow } from "../hooks/useHistory";

interface Props {
  data: (SignalRow & { open: number; high: number; low: number; close: number })[];
  symbol: string;
}

type IndicatorTab = "rsi" | "macd" | "atr";

export const PriceChart: React.FC<Props> = ({ data, symbol }) => {
  const priceContainerRef = useRef<HTMLDivElement>(null);
  const indicatorContainerRef = useRef<HTMLDivElement>(null);
  
  const [activeTab, setActiveTab] = useState<IndicatorTab>("rsi");
  const visibleLogicalRangeRef = useRef<any>(null);

  // Pre-sort and deduplicate data by timestamp
  const sortedData = useMemo(() => {
    const seen = new Set<number>();
    const result: any[] = [];
    const sorted = [...data].sort((a, b) => a.timestamp_ms - b.timestamp_ms);
    for (const item of sorted) {
      const timeSec = Math.floor(item.timestamp_ms / 1000);
      if (!seen.has(timeSec)) {
        seen.add(timeSec);
        result.push({
          ...item,
          timeSec,
        });
      }
    }
    return result;
  }, [data]);

  // Extract latest price metrics for the header display
  const latestBar = useMemo(() => {
    if (sortedData.length === 0) return null;
    return sortedData[sortedData.length - 1];
  }, [sortedData]);

  useEffect(() => {
    if (!priceContainerRef.current || !indicatorContainerRef.current || sortedData.length === 0) return;

    const priceContainer = priceContainerRef.current;
    const indicatorContainer = indicatorContainerRef.current;

    // Common styling configs matching premium dark Vercel/TradingView aesthetics
    const commonChartOptions = {
      layout: {
        background: { type: ColorType.Solid, color: "rgba(13, 17, 28, 0.5)" },
        textColor: "#94a3b8",
        fontFamily: "-apple-system, BlinkMacSystemFont, 'Trebuchet MS', Roboto, Ubuntu, sans-serif",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: "rgba(255, 255, 255, 0.05)" },
        horzLines: { color: "rgba(255, 255, 255, 0.05)" },
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: {
          color: "rgba(156, 163, 175, 0.4)",
          width: 1 as any,
          style: LineStyle.LargeDashed,
          labelBackgroundColor: "#2a2e39",
        },
        horzLine: {
          color: "rgba(156, 163, 175, 0.4)",
          width: 1 as any,
          style: LineStyle.LargeDashed,
          labelBackgroundColor: "#2a2e39",
        },
      },
      timeScale: {
        borderColor: "rgba(255, 255, 255, 0.08)",
        timeVisible: true,
        secondsVisible: false,
        rightOffset: 15,
        barSpacing: 8,
      },
      rightPriceScale: {
        borderColor: "rgba(255, 255, 255, 0.08)",
      },
    };

    // 1. Create Price & Overlays Chart
    const priceChart = createChart(priceContainer, {
      ...commonChartOptions,
      width: priceContainer.clientWidth,
      height: 270,
    } as any);

    const candlestickSeries = priceChart.addCandlestickSeries({
      upColor: "#26a69a",
      downColor: "#ef5350",
      borderVisible: true,
      borderColor: "#374151",
      borderUpColor: "#26a69a",
      borderDownColor: "#ef5350",
      wickUpColor: "#26a69a",
      wickDownColor: "#ef5350",
    });

    candlestickSeries.setData(
      sortedData.map((d) => ({
        time: d.timeSec,
        open: d.open,
        high: d.high,
        low: d.low,
        close: d.close,
      }))
    );

    // Overlay EMA Short (yellow)
    const emaShortSeries = priceChart.addLineSeries({
      color: "#f59e0b",
      lineWidth: 2,
      title: "EMA 9",
    });
    emaShortSeries.setData(
      sortedData
        .filter((d) => d.ema_short != null)
        .map((d) => ({ time: d.timeSec, value: d.ema_short }))
    );

    // Overlay EMA Long (pink)
    const emaLongSeries = priceChart.addLineSeries({
      color: "#ec4899",
      lineWidth: 2,
      title: "EMA 21",
    });
    emaLongSeries.setData(
      sortedData
        .filter((d) => d.ema_long != null)
        .map((d) => ({ time: d.timeSec, value: d.ema_long }))
    );

    // Bollinger Bands Upper (dashed blue)
    const bbUpperSeries = priceChart.addLineSeries({
      color: "#3b82f6",
      lineWidth: 1,
      lineStyle: LineStyle.Dashed,
      title: "BB Upper",
    });
    bbUpperSeries.setData(
      sortedData
        .filter((d) => d.bb_upper != null)
        .map((d) => ({ time: d.timeSec, value: d.bb_upper }))
    );

    // Bollinger Bands Lower (dashed blue)
    const bbLowerSeries = priceChart.addLineSeries({
      color: "#3b82f6",
      lineWidth: 1,
      lineStyle: LineStyle.Dashed,
      title: "BB Lower",
    });
    bbLowerSeries.setData(
      sortedData
        .filter((d) => d.bb_lower != null)
        .map((d) => ({ time: d.timeSec, value: d.bb_lower }))
    );

    // Bollinger Bands Middle (dotted slate)
    const bbMiddleSeries = priceChart.addLineSeries({
      color: "#64748b",
      lineWidth: 1,
      lineStyle: LineStyle.Dotted,
      title: "BB Mid",
    });
    bbMiddleSeries.setData(
      sortedData
        .filter((d) => d.bb_middle != null)
        .map((d) => ({ time: d.timeSec, value: d.bb_middle }))
    );

    // 2. Create Selected Indicator Chart
    const indicatorChart = createChart(indicatorContainer, {
      ...commonChartOptions,
      width: indicatorContainer.clientWidth,
      height: 140,
    } as any);

    if (activeTab === "rsi") {
      // Relative Strength Index Pane
      const rsiSeries = indicatorChart.addLineSeries({
        color: "#818cf8",
        lineWidth: 2,
        title: "RSI (14)",
      });
      rsiSeries.setData(
        sortedData
          .filter((d) => d.rsi != null)
          .map((d) => ({ time: d.timeSec, value: d.rsi }))
      );

      // Add horizontal TradingView oversold/overbought lines
      rsiSeries.createPriceLine({
        price: 70,
        color: "rgba(244, 63, 94, 0.45)",
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: "Overbought (70)",
      });
      rsiSeries.createPriceLine({
        price: 30,
        color: "rgba(16, 185, 129, 0.45)",
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: "Oversold (30)",
      });
    } else if (activeTab === "macd") {
      // MACD Pane
      // 1. MACD Line (green)
      const macdLineSeries = indicatorChart.addLineSeries({
        color: "#10b981",
        lineWidth: 2,
        title: "MACD Line",
      });
      macdLineSeries.setData(
        sortedData
          .filter((d) => d.macd_line != null)
          .map((d) => ({ time: d.timeSec, value: d.macd_line }))
      );

      // 2. Signal Line (orange)
      const macdSignalSeries = indicatorChart.addLineSeries({
        color: "#f59e0b",
        lineWidth: 2,
        title: "Signal Line",
      });
      macdSignalSeries.setData(
        sortedData
          .filter((d) => d.macd_signal != null)
          .map((d) => ({ time: d.timeSec, value: d.macd_signal }))
      );

      // 3. Histogram Series (bar colored green/red depending on value direction)
      const macdHistSeries = indicatorChart.addHistogramSeries({
        priceFormat: { type: "price", precision: 4 },
      });
      macdHistSeries.setData(
        sortedData
          .filter((d) => d.macd_hist != null)
          .map((d) => ({
            time: d.timeSec,
            value: d.macd_hist,
            color: d.macd_hist >= 0 ? "rgba(16, 185, 129, 0.45)" : "rgba(244, 63, 94, 0.45)",
          }))
      );
    } else if (activeTab === "atr") {
      // Volatility (ATR) Pane
      const atrSeries = indicatorChart.addLineSeries({
        color: "#fb923c",
        lineWidth: 2,
        title: "ATR (14)",
      });
      atrSeries.setData(
        sortedData
          .filter((d) => d.atr != null)
          .map((d) => ({ time: d.timeSec, value: d.atr }))
      );
    }

    // 3. Synchronize Timescale Range (Lockstep Pan & Zoom)
    let isSyncing = false;
    const priceTimeScale = priceChart.timeScale();
    const indicatorTimeScale = indicatorChart.timeScale();

    const handlePriceTimeScaleChange = () => {
      if (isSyncing) return;
      const logicalRange = priceTimeScale.getVisibleLogicalRange();
      if (logicalRange) {
        isSyncing = true;
        indicatorTimeScale.setVisibleLogicalRange(logicalRange);
        visibleLogicalRangeRef.current = logicalRange;
        isSyncing = false;
      }
    };

    const handleIndicatorTimeScaleChange = () => {
      if (isSyncing) return;
      const logicalRange = indicatorTimeScale.getVisibleLogicalRange();
      if (logicalRange) {
        isSyncing = true;
        priceTimeScale.setVisibleLogicalRange(logicalRange);
        visibleLogicalRangeRef.current = logicalRange;
        isSyncing = false;
      }
    };

    priceTimeScale.subscribeVisibleLogicalRangeChange(handlePriceTimeScaleChange);
    indicatorTimeScale.subscribeVisibleLogicalRangeChange(handleIndicatorTimeScaleChange);

    // Restore saved logical range or fit content
    if (visibleLogicalRangeRef.current) {
      priceTimeScale.setVisibleLogicalRange(visibleLogicalRangeRef.current);
      indicatorTimeScale.setVisibleLogicalRange(visibleLogicalRangeRef.current);
    } else {
      priceTimeScale.fitContent();
    }

    // Window Resize Handling
    const handleResize = () => {
      priceChart.applyOptions({ width: priceContainer.clientWidth });
      indicatorChart.applyOptions({ width: indicatorContainer.clientWidth });
    };
    window.addEventListener("resize", handleResize);

    return () => {
      window.removeEventListener("resize", handleResize);
      priceTimeScale.unsubscribeVisibleLogicalRangeChange(handlePriceTimeScaleChange);
      indicatorTimeScale.unsubscribeVisibleLogicalRangeChange(handleIndicatorTimeScaleChange);
      priceChart.remove();
      indicatorChart.remove();
    };
  }, [sortedData, activeTab]);

  if (sortedData.length === 0) {
    return (
      <div style={{ background: "rgba(13, 17, 28, 0.45)", border: "1px solid rgba(255,255,255,0.06)", borderRadius: 14, padding: "40px 16px", color: "#64748b", fontSize: 13, textAlign: "center" }}>
        No price history yet — waiting for database synchronization...
      </div>
    );
  }

  // Calculate price changes for header metrics
  const isUp = latestBar && latestBar.close >= latestBar.open;
  const pctChange = latestBar && latestBar.open ? ((latestBar.close - latestBar.open) / latestBar.open) * 100 : 0;

  return (
    <div className="glass-panel" style={{ padding: "16px 20px", display: "flex", flexDirection: "column", gap: 12 }}>
      
      {/* ── TradingView-style Analytics Header display ── */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 10, borderBottom: "1px solid rgba(255,255,255,0.05)", paddingBottom: 10 }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: 12 }}>
          <span style={{ fontSize: 16, fontWeight: 800, color: "#f8fafc" }}>{symbol}</span>
          <span style={{ fontSize: 11, color: "#64748b", fontWeight: 700 }}>BINANCE MARKET FEED</span>
        </div>
        
        {latestBar && (
          <div style={{ display: "flex", gap: 16, fontSize: 12 }}>
            <div style={{ display: "flex", gap: 4 }}>
              <span style={{ color: "#64748b" }}>O</span>
              <span style={{ color: "#f1f5f9", fontFamily: "monospace", fontWeight: 700 }}>{latestBar.open.toLocaleString()}</span>
            </div>
            <div style={{ display: "flex", gap: 4 }}>
              <span style={{ color: "#64748b" }}>H</span>
              <span style={{ color: "#10b981", fontFamily: "monospace", fontWeight: 700 }}>{latestBar.high.toLocaleString()}</span>
            </div>
            <div style={{ display: "flex", gap: 4 }}>
              <span style={{ color: "#64748b" }}>L</span>
              <span style={{ color: "#f43f5e", fontFamily: "monospace", fontWeight: 700 }}>{latestBar.low.toLocaleString()}</span>
            </div>
            <div style={{ display: "flex", gap: 4 }}>
              <span style={{ color: "#64748b" }}>C</span>
              <span style={{ color: isUp ? "#10b981" : "#f43f5e", fontFamily: "monospace", fontWeight: 700 }}>{latestBar.close.toLocaleString()}</span>
            </div>
            <div style={{ display: "flex", gap: 4 }}>
              <span style={{ color: isUp ? "#10b981" : "#f43f5e", fontFamily: "monospace", fontWeight: 700 }}>
                {isUp ? "+" : ""}{pctChange.toFixed(2)}%
              </span>
            </div>
          </div>
        )}
      </div>

      {/* ── Main Price Candlestick Chart Pane ── */}
      <div ref={priceContainerRef} style={{ width: "100%", height: 270, position: "relative" }} />

      {/* ── Segmented Indicator Tabs Selector Bar ── */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", borderTop: "1px solid rgba(255,255,255,0.05)", borderBottom: "1px solid rgba(255,255,255,0.05)", padding: "6px 0", background: "rgba(255,255,255,0.01)" }}>
        <span style={{ fontSize: 10, color: "#64748b", fontWeight: 800, textTransform: "uppercase", letterSpacing: "0.5px" }}>
          Indicator Pane
        </span>
        <div style={{ display: "flex", gap: 4 }}>
          {([
            { key: "rsi", label: "RSI (14)" },
            { key: "macd", label: "MACD (12, 26, 9)" },
            { key: "atr", label: "Volatility (ATR)" }
          ] as const).map((tab) => (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              style={{
                background: activeTab === tab.key ? "rgba(56, 189, 248, 0.12)" : "transparent",
                border: activeTab === tab.key ? "1px solid rgba(56, 189, 248, 0.25)" : "1px solid transparent",
                borderRadius: 6,
                padding: "3px 10px",
                color: activeTab === tab.key ? "#38bdf8" : "#64748b",
                cursor: "pointer",
                fontSize: 11,
                fontWeight: 700,
                transition: "all 0.15s ease",
              }}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* ── Secondary Indicator Chart Pane (Synchronized) ── */}
      <div ref={indicatorContainerRef} style={{ width: "100%", height: 140, position: "relative" }} />
    </div>
  );
};

// Dummy exports for backward compatibility to prevent build errors elsewhere
export const RSIChart: React.FC<any> = () => null;
export const MACDChart: React.FC<any> = () => null;
export const VolumeChart: React.FC<any> = () => null;
