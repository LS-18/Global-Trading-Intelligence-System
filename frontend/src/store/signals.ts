import { create } from "zustand";
import type { SignalSnapshot } from "../types";

interface SignalsState {
  signals: SignalSnapshot[];
  connected: boolean;
  setSignals: (signals: SignalSnapshot[]) => void;
  setConnected: (v: boolean) => void;
}

export const useSignalsStore = create<SignalsState>((set) => ({
  signals: [],
  connected: false,
  setSignals: (signals) => set({ signals }),
  setConnected: (connected) => set({ connected }),
}));
