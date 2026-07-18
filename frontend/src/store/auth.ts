import { create } from "zustand";
import { persist } from "zustand/middleware";

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  username: string | null;
  role: string | null;
  setTokens: (access: string, refresh: string) => void;
  setUser: (username: string, role: string) => void;
  logout: () => void;
  isAuthenticated: () => boolean;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      accessToken: null,
      refreshToken: null,
      username: null,
      role: null,
      setTokens: (accessToken, refreshToken) => set({ accessToken, refreshToken }),
      setUser: (username, role) => set({ username, role }),
      logout: () =>
        set({ accessToken: null, refreshToken: null, username: null, role: null }),
      isAuthenticated: () => !!get().accessToken,
    }),
    { name: "ti-auth" }
  )
);
