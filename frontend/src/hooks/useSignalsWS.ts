import { useEffect, useRef } from "react";
import { useSignalsStore } from "../store/signals";

const WS_URL =
  import.meta.env.VITE_WS_URL ?? "/api/v1/signals/ws";

const RECONNECT_DELAY_MS = 3000;

export function useSignalsWS(): void {
  const setSignals = useSignalsStore((s) => s.setSignals);
  const setConnected = useSignalsStore((s) => s.setConnected);
  const wsRef = useRef<WebSocket | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    let destroyed = false;

    function connect() {
      if (destroyed) return;
      let targetUrl = WS_URL;
      if (!targetUrl.startsWith("ws://") && !targetUrl.startsWith("wss://")) {
        const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
        const host = window.location.host;
        const separator = targetUrl.startsWith("/") ? "" : "/";
        targetUrl = `${protocol}//${host}${separator}${targetUrl}`;
      }
      const ws = new WebSocket(targetUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        setConnected(true);
      };

      ws.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data as string);
          setSignals(Array.isArray(data) ? data : []);
        } catch {
          // ignore malformed frames
        }
      };

      ws.onclose = () => {
        setConnected(false);
        if (!destroyed) {
          timerRef.current = setTimeout(connect, RECONNECT_DELAY_MS);
        }
      };

      ws.onerror = () => {
        ws.close();
      };
    }

    connect();

    return () => {
      destroyed = true;
      if (timerRef.current) clearTimeout(timerRef.current);
      wsRef.current?.close();
    };
  }, [setSignals, setConnected]);
}
