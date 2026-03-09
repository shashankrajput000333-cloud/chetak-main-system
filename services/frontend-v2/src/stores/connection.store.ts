import { create } from "zustand";
import type { ConnectionStatus } from "@/types/ui";

interface ConnectionState {
  status: ConnectionStatus;
  reconnectCount: number;
  lastPong: number;
  setStatus: (status: ConnectionStatus) => void;
  incrementReconnect: () => void;
  resetReconnect: () => void;
  updateLastPong: (timestamp: number) => void;
}

export const useConnectionStore = create<ConnectionState>()((set) => ({
  status: "disconnected",
  reconnectCount: 0,
  lastPong: 0,
  setStatus: (status) => set({ status }),
  incrementReconnect: () => set((state) => ({ reconnectCount: state.reconnectCount + 1 })),
  resetReconnect: () => set({ reconnectCount: 0 }),
  updateLastPong: (lastPong) => set({ lastPong }),
}));
