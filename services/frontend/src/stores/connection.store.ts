import { create } from "zustand";

export type ConnectionStatus = "connected" | "disconnected" | "reconnecting";

interface ConnectionState {
  status: ConnectionStatus;
  reconnectAttempts: number;
  lastPong: number;
  setStatus: (status: ConnectionStatus) => void;
  incrementReconnect: () => void;
  resetReconnect: () => void;
  updateLastPong: (ts: number) => void;
}

export const useConnectionStore = create<ConnectionState>((set) => ({
  status: "disconnected",
  reconnectAttempts: 0,
  lastPong: 0,
  setStatus: (status) => set({ status }),
  incrementReconnect: () => set((s) => ({ reconnectAttempts: s.reconnectAttempts + 1 })),
  resetReconnect: () => set({ reconnectAttempts: 0 }),
  updateLastPong: (ts) => set({ lastPong: ts }),
}));
