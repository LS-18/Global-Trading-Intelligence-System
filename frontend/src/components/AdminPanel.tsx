/**
 * AdminPanel — user management for admin role.
 * Lists all users, allows role promotion/demotion and deletion.
 */
import React, { useState, useEffect, useCallback } from "react";
import { apiFetch } from "../hooks/useApi";
import { useAuthStore } from "../store/auth";

interface User {
  id: number;
  username: string;
  email: string;
  role: "viewer" | "trader" | "admin";
}

const ROLES: User["role"][] = ["viewer", "trader", "admin"];

const ROLE_COLOR: Record<string, string> = {
  admin:  "#FFB300",
  trader: "#00D964",
  viewer: "#A9B4BC",
};

export const AdminPanel: React.FC = () => {
  const { role: myRole, username: myUsername } = useAuthStore();
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState<string | null>(null); // username being saved

  const fetchUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch("/api/v1/admin/users");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setUsers(await res.json());
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchUsers(); }, [fetchUsers]);

  if (myRole !== "admin") {
    return (
      <div style={{ color: "#FF4A4A", fontSize: 13, padding: 24 }}>
        Admin role required to access this panel.
      </div>
    );
  }

  async function changeRole(username: string, role: User["role"]) {
    setSaving(username);
    try {
      const res = await apiFetch(`/api/v1/admin/users/${username}/role`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ role }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const updated: User = await res.json();
      setUsers((prev) => prev.map((u) => (u.username === username ? updated : u)));
    } catch (e) {
      setError(String(e));
    } finally {
      setSaving(null);
    }
  }

  async function deleteUser(username: string) {
    if (!confirm(`Delete user "${username}"? This cannot be undone.`)) return;
    setSaving(username);
    try {
      const res = await apiFetch(`/api/v1/admin/users/${username}`, { method: "DELETE" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setUsers((prev) => prev.filter((u) => u.username !== username));
    } catch (e) {
      setError(String(e));
    } finally {
      setSaving(null);
    }
  }

  return (
    <div style={{ fontFamily: "'JetBrains Mono','IBM Plex Mono',ui-monospace,monospace" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16 }}>
        <h2 style={{ fontSize: 14, fontWeight: 700, color: "#FFB300", letterSpacing: 1 }}>
          USER MANAGEMENT
        </h2>
        <button
          onClick={fetchUsers}
          disabled={loading}
          style={{
            background: "none", border: "1px solid #232B32", color: "#A9B4BC",
            padding: "4px 12px", cursor: "pointer", fontSize: 11,
            fontFamily: "inherit",
          }}
        >
          {loading ? "LOADING…" : "REFRESH ↺"}
        </button>
      </div>

      {error && (
        <div style={{ color: "#FF4A4A", fontSize: 12, marginBottom: 12, padding: "8px 12px", background: "#1A0D0D", borderRadius: 4 }}>
          {error}
        </div>
      )}

      <div style={{ background: "#12161A", borderRadius: 8, overflow: "hidden", border: "1px solid #232B32" }}>
        {/* Table header */}
        <div style={{ display: "grid", gridTemplateColumns: "40px 1fr 1fr 100px 80px", padding: "8px 14px", background: "#171D22", fontSize: 10, letterSpacing: 1, color: "#8B96A0", fontWeight: 700 }}>
          <span>ID</span><span>USERNAME</span><span>EMAIL</span><span>ROLE</span><span>ACTION</span>
        </div>

        {users.map((user) => {
          const isSelf = user.username === myUsername;
          const busy = saving === user.username;
          return (
            <div
              key={user.id}
              style={{
                display: "grid",
                gridTemplateColumns: "40px 1fr 1fr 100px 80px",
                padding: "10px 14px",
                borderTop: "1px solid #1A2027",
                fontSize: 12,
                alignItems: "center",
                opacity: busy ? 0.6 : 1,
              }}
            >
              <span style={{ color: "#8B96A0" }}>{user.id}</span>
              <span style={{ color: "#F1F4F6", fontWeight: isSelf ? 700 : 400 }}>
                {user.username}{isSelf && <span style={{ color: "#FFB300", marginLeft: 6, fontSize: 10 }}>YOU</span>}
              </span>
              <span style={{ color: "#A9B4BC", fontSize: 11 }}>{user.email}</span>
              <span>
                {isSelf ? (
                  <span style={{ color: ROLE_COLOR[user.role], fontWeight: 700, fontSize: 11 }}>{user.role.toUpperCase()}</span>
                ) : (
                  <select
                    value={user.role}
                    disabled={busy}
                    onChange={(e) => changeRole(user.username, e.target.value as User["role"])}
                    style={{
                      background: "#0A0C0E", border: "1px solid #232B32",
                      color: ROLE_COLOR[user.role], fontFamily: "inherit",
                      fontSize: 11, padding: "2px 6px", cursor: "pointer",
                    }}
                  >
                    {ROLES.map((r) => (
                      <option key={r} value={r}>{r.toUpperCase()}</option>
                    ))}
                  </select>
                )}
              </span>
              <span>
                {!isSelf && (
                  <button
                    onClick={() => deleteUser(user.username)}
                    disabled={busy}
                    style={{
                      background: "none", border: "1px solid #3a1a1a",
                      color: "#FF4A4A", fontFamily: "inherit", fontSize: 10,
                      padding: "3px 8px", cursor: busy ? "not-allowed" : "pointer",
                    }}
                  >
                    {busy ? "…" : "DEL"}
                  </button>
                )}
              </span>
            </div>
          );
        })}

        {users.length === 0 && !loading && (
          <div style={{ padding: "20px 14px", color: "#8B96A0", fontSize: 12 }}>No users found.</div>
        )}
      </div>
    </div>
  );
};
