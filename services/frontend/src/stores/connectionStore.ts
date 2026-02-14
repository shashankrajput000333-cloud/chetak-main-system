import { create } from "zustand";

export type ConnectionStatus = "connected" | "reconnecting" | "disconnected";

interface ConnectionState {
  status: ConnectionStatus;
  reconnectAttempts: number;
  lastPong: number | null;
  
  setStatus: (status: ConnectionStatus) => void;
  updateLastPong: (timestamp: number) => void;
  incrementReconnect: () => void;
  resetReconnect: () => void;
}

export const useConnectionStore = create<ConnectionState>((set) => ({
  status: "disconnected",
  reconnectAttempts: 0,
  lastPong: null,

  setStatus: (status: ConnectionStatus) => set({ status }),

  updateLastPong: (timestamp: number) => set({ lastPong: timestamp }),

  incrementReconnect: () =>
    set((state) => ({
      reconnectAttempts: state.reconnectAttempts + 1,
    })),

  resetReconnect: () => set({ reconnectAttempts: 0 }),
}));
