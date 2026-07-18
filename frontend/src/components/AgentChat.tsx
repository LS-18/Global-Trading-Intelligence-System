import React, { useState, useRef, useEffect, useCallback } from "react";
import { useAuthStore } from "../store/auth";
import { apiFetch } from "../hooks/useApi";

interface Message {
  role: "user" | "agent";
  content: string;
}

const MONO = "'JetBrains Mono','IBM Plex Mono',ui-monospace,monospace";
const C = {
  panel: "#12161A", panelAlt: "#171D22", border: "#232B32",
  amber: "#FFB300", text: "#F1F4F6", dim: "#A9B4BC", faint: "#8B96A0",
  userBubble: "#1C2A4A", agentBubble: "#171D22", red: "#FF4A4A",
};

export const AgentChat: React.FC = () => {
  const { username } = useAuthStore();
  const sessionId = `chat-${username ?? "guest"}`;

  const [messages, setMessages] = useState<Message[]>([
    {
      role: "agent",
      content:
        "SYSTEM READY. Ask me about market conditions, live signals, risk sizing, or trading strategy. I remember this conversation.",
    },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [clearing, setClearing] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  // Fetch history on mount / sessionId change
  useEffect(() => {
    let active = true;
    async function loadHistory() {
      if (!username) return;
      try {
        const res = await apiFetch(`/api/v1/agent/history/${sessionId}`);
        if (!res.ok) throw new Error();
        const rawHistory: { role: string; content: string }[] = await res.json();
        if (active && rawHistory.length > 0) {
          const mapped: Message[] = rawHistory.map((item) => ({
            role: item.role === "assistant" ? "agent" : "user",
            content: item.content,
          }));
          setMessages(mapped);
        }
      } catch (e) {
        // ignore errors, keep default welcome message
      }
    }
    loadHistory();
    return () => {
      active = false;
    };
  }, [sessionId, username]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSend = useCallback(async () => {
    const question = input.trim();
    if (!question || loading) return;
    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: question }]);
    setLoading(true);
    try {
      const res = await apiFetch("/api/v1/agent/query", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, session_id: sessionId }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setMessages((prev) => [...prev, { role: "agent", content: data.answer }]);
    } catch (e) {
      setMessages((prev) => [
        ...prev,
        { role: "agent", content: `ERROR: ${String(e)}` },
      ]);
    } finally {
      setLoading(false);
    }
  }, [input, loading, sessionId]);

  const handleClear = useCallback(async () => {
    setClearing(true);
    try {
      await apiFetch("/api/v1/agent/clear", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId }),
      });
      setMessages([
        { role: "agent", content: "MEMORY CLEARED. Starting a fresh conversation." },
      ]);
    } catch {
      // ignore
    } finally {
      setClearing(false);
    }
  }, [sessionId]);

  function handleKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Enter" && !e.shiftKey) handleSend();
  }

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        height: "100%",
        background: C.panel,
        border: `1px solid ${C.border}`,
        fontFamily: MONO,
      }}
    >
      {/* Header */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          padding: "10px 14px",
          background: C.panelAlt,
          borderBottom: `1px solid ${C.border}`,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span
            style={{
              width: 6, height: 6, borderRadius: "50%",
              background: C.amber,
              display: "inline-block",
              boxShadow: `0 0 6px ${C.amber}`,
            }}
          />
          <span style={{ fontSize: 11, fontWeight: 700, color: C.amber, letterSpacing: 1.5 }}>
            TRADING AGENT
          </span>
          <span style={{ fontSize: 10, color: C.faint, marginLeft: 4 }}>
            SESSION: {sessionId}
          </span>
        </div>
        <button
          onClick={handleClear}
          disabled={clearing}
          title="Clear conversation memory"
          style={{
            background: "none",
            border: `1px solid ${C.border}`,
            color: C.dim,
            fontFamily: MONO,
            fontSize: 10,
            padding: "3px 10px",
            cursor: clearing ? "not-allowed" : "pointer",
            letterSpacing: 0.5,
          }}
          onMouseEnter={(e) => {
            (e.target as HTMLElement).style.color = C.red;
            (e.target as HTMLElement).style.borderColor = C.red;
          }}
          onMouseLeave={(e) => {
            (e.target as HTMLElement).style.color = C.dim;
            (e.target as HTMLElement).style.borderColor = C.border;
          }}
        >
          {clearing ? "CLEARING…" : "CLEAR MEMORY ✕"}
        </button>
      </div>

      {/* Messages */}
      <div
        style={{
          flex: 1,
          overflowY: "auto",
          padding: "14px 14px 8px",
          display: "flex",
          flexDirection: "column",
          gap: 10,
        }}
      >
        {messages.map((msg, i) => (
          <div
            key={i}
            style={{
              alignSelf: msg.role === "user" ? "flex-end" : "flex-start",
              background: msg.role === "user" ? C.userBubble : C.agentBubble,
              border: `1px solid ${msg.role === "user" ? "#2a4a8a" : C.border}`,
              padding: "8px 12px",
              maxWidth: "85%",
              fontSize: 12,
              lineHeight: 1.6,
              color: C.text,
            }}
          >
            {msg.role === "agent" && (
              <span style={{ color: C.amber, fontSize: 9, fontWeight: 700, letterSpacing: 1, display: "block", marginBottom: 4 }}>
                AGENT ▸
              </span>
            )}
            <span style={{ whiteSpace: "pre-wrap" }}>{msg.content}</span>
          </div>
        ))}
        {loading && (
          <div
            style={{
              alignSelf: "flex-start",
              background: C.agentBubble,
              border: `1px solid ${C.border}`,
              padding: "8px 12px",
              fontSize: 12,
              color: C.faint,
            }}
          >
            <span style={{ color: C.amber, fontSize: 9, fontWeight: 700, letterSpacing: 1, display: "block", marginBottom: 4 }}>
              AGENT ▸
            </span>
            PROCESSING
            <span style={{ animation: "ntf-pulse 1s infinite" }}>…</span>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div
        style={{
          padding: "10px 14px",
          borderTop: `1px solid ${C.border}`,
          display: "flex",
          gap: 8,
          background: C.panelAlt,
        }}
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask about signals, risk, strategy…"
          disabled={loading}
          aria-label="Agent question"
          style={{
            flex: 1,
            background: "#0A0C0E",
            border: `1px solid ${C.border}`,
            color: C.text,
            fontFamily: MONO,
            fontSize: 12,
            padding: "8px 12px",
            outline: "none",
          }}
        />
        <button
          onClick={handleSend}
          disabled={loading || !input.trim()}
          aria-label="Send"
          style={{
            background: loading || !input.trim() ? "#1a2040" : "#1e3a80",
            border: `1px solid ${loading || !input.trim() ? C.border : "#3b4cca"}`,
            color: loading || !input.trim() ? C.faint : "#fff",
            fontFamily: MONO,
            fontSize: 11,
            fontWeight: 700,
            padding: "8px 16px",
            cursor: loading || !input.trim() ? "not-allowed" : "pointer",
            letterSpacing: 1,
          }}
        >
          SEND ▸
        </button>
      </div>
    </div>
  );
};
