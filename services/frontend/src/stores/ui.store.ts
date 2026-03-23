import { create } from "zustand";

export type Density = "compact" | "normal" | "relaxed";

interface UIState {
  density: Density;
  chatPanelOpen: boolean;
  sidebarExpanded: boolean;
  setDensity: (density: Density) => void;
  toggleChatPanel: () => void;
  setChatPanelOpen: (open: boolean) => void;
  toggleSidebar: () => void;
}

export const useUIStore = create<UIState>((set) => ({
  density: "normal",
  chatPanelOpen: false,
  sidebarExpanded: false,
  setDensity: (density) => set({ density }),
  toggleChatPanel: () => set((s) => ({ chatPanelOpen: !s.chatPanelOpen })),
  setChatPanelOpen: (open) => set({ chatPanelOpen: open }),
  toggleSidebar: () => set((s) => ({ sidebarExpanded: !s.sidebarExpanded })),
}));
