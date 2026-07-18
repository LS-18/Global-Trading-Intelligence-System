/**
 * useNewsData
 * Fetches live news items for each NotifierGrid category from the API.
 * Falls back to the static dataset when the API is unavailable or
 * NEWS_API_KEY is not configured (returns empty array).
 * Polls every 5 minutes.
 */
import { useState, useEffect, useCallback } from "react";
import { apiFetch } from "./useApi";

export interface NewsItem {
  m: number;
  tag: string;
  h: string;
  s: "pos" | "neg" | "neu";
  score: number;
  url?: string;
  description?: string;
}

type CategoryKey = "news" | "oil" | "commodities" | "indices" | "crypto";

const POLL_INTERVAL_MS = 5 * 60 * 1000; // 5 minutes

export function useNewsData(category: CategoryKey): {
  items: NewsItem[];
  live: boolean;
  loading: boolean;
} {
  const [items, setItems] = useState<NewsItem[]>([]);
  const [live, setLive] = useState(false);
  const [loading, setLoading] = useState(false);

  const fetch_ = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch(`/api/v1/news/${category}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data: NewsItem[] = await res.json();
      if (data.length > 0) {
        setItems(data);
        setLive(true);
      }
    } catch {
      // Silently fall back — NotifierGrid will use static data
      setLive(false);
    } finally {
      setLoading(false);
    }
  }, [category]);

  useEffect(() => {
    fetch_();
    const id = setInterval(fetch_, POLL_INTERVAL_MS);
    return () => clearInterval(id);
  }, [fetch_]);

  return { items, live, loading };
}
