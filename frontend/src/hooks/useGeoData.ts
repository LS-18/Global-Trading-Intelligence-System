/**
 * useGeoData
 * Polls geo-intelligence endpoints for world map choropleth data,
 * global indices, and commodities. Also provides on-demand fetchers
 * for country-specific news, index, and flow data.
 */
import { useState, useEffect, useCallback } from "react";
import { apiFetch } from "./useApi";

export interface CountryImpact {
  iso_code: string;
  net_score: number;
  pos_score: number;
  neg_score: number;
  article_count: number;
}

export interface CountryInfo {
  iso_code: string;
  name: string;
  region: string;
  latitude: number;
  longitude: number;
  primary_index_ticker: string;
  current_value: number | null;
  change_pct: number | null;
  impact_1h: number;
  impact_4h: number;
  impact_24h: number;
  articles_1h: number;
}

export interface IndexRow {
  ticker: string;
  country_iso: string;
  name: string;
  current_value: number | null;
  change_pct: number | null;
  last_updated: string | null;
  country_name?: string;
}

export interface CommodityRow {
  ticker: string;
  name: string;
  price: number | null;
  unit: string;
  change_pct: number | null;
  last_updated: string | null;
}

export interface NewsRow {
  id: number;
  headline: string;
  source: string;
  published_at: string;
  sentiment_score: number | null;
  impact_score: number | null;
  entities: { name: string; type: string; country: string }[];
  description: string;
  raw_url: string;
  category: string;
}

export interface FlowRow {
  market_id: string;
  category: string;
  net_value: number;
  top_bought: string[];
  top_sold: string[];
  date: string;
  currency: string;
}

const IMPACT_POLL_MS  = 30_000;  // 30 s
const INDICES_POLL_MS = 60_000;  // 60 s

async function fetchJson<T>(path: string): Promise<T | null> {
  try {
    const res = await apiFetch(path);
    if (!res.ok) return null;
    return res.json() as Promise<T>;
  } catch {
    return null;
  }
}

export function useGeoData(windowHours: number = 1) {
  const [countryImpact, setCountryImpact] = useState<CountryImpact[]>([]);
  const [countries,     setCountries]     = useState<CountryInfo[]>([]);
  const [indices,       setIndices]       = useState<IndexRow[]>([]);
  const [commodities,   setCommodities]   = useState<CommodityRow[]>([]);
  const [loading,       setLoading]       = useState(true);

  const fetchImpact = useCallback(async () => {
    const data = await fetchJson<CountryImpact[]>(
      `/api/v1/geo/country-impact?window=${windowHours}`
    );
    if (data) setCountryImpact(data);
  }, [windowHours]);

  const fetchCountries = useCallback(async () => {
    const data = await fetchJson<CountryInfo[]>("/api/v1/geo/countries");
    if (data) setCountries(data);
  }, []);

  const fetchIndices = useCallback(async () => {
    const data = await fetchJson<IndexRow[]>("/api/v1/geo/indices");
    if (data) setIndices(data);
  }, []);

  const fetchCommodities = useCallback(async () => {
    const data = await fetchJson<CommodityRow[]>("/api/v1/geo/commodities");
    if (data) setCommodities(data);
  }, []);

  // Initial load
  useEffect(() => {
    (async () => {
      setLoading(true);
      await Promise.all([fetchImpact(), fetchCountries(), fetchIndices(), fetchCommodities()]);
      setLoading(false);
    })();
  }, [fetchImpact, fetchCountries, fetchIndices, fetchCommodities]);

  // Polling
  useEffect(() => {
    const t1 = setInterval(fetchImpact, IMPACT_POLL_MS);
    const t2 = setInterval(fetchIndices, INDICES_POLL_MS);
    const t3 = setInterval(fetchCommodities, INDICES_POLL_MS);
    return () => { clearInterval(t1); clearInterval(t2); clearInterval(t3); };
  }, [fetchImpact, fetchIndices, fetchCommodities]);

  // On-demand per-country fetchers
  const fetchCountryNews = useCallback(
    (iso: string, window: number = 24) =>
      fetchJson<NewsRow[]>(`/api/v1/geo/country/${iso}/news?window=${window}&limit=20`),
    []
  );

  const fetchCountryIndex = useCallback(
    (iso: string) => fetchJson<IndexRow[]>(`/api/v1/geo/country/${iso}/index`),
    []
  );

  const fetchCountryFlows = useCallback(
    (iso: string) => fetchJson<FlowRow[]>(`/api/v1/geo/country/${iso}/flows`),
    []
  );

  return {
    countryImpact,
    countries,
    indices,
    commodities,
    loading,
    fetchCountryNews,
    fetchCountryIndex,
    fetchCountryFlows,
  };
}
