import { create } from "zustand";
import { persist } from "zustand/middleware";

export type Density = "compact" | "normal" | "relaxed";

interface UIState {
  density: Density;
  activeWorkspace: string;
  linkedSymbol: string | null;
  setDensity: (density: Density) => void;
  setActiveWorkspace: (name: string) => void;
  setLinkedSymbol: (symbol: string | null) => void;
}

export const useUIStore = create<UIState>()(
  persist(
    (set) => ({
      density: "normal",
      activeWorkspace: "default",
      linkedSymbol: null,
      setDensity: (density) => set({ density }),
      setActiveWorkspace: (activeWorkspace) => set({ activeWorkspace }),
      setLinkedSymbol: (linkedSymbol) => set({ linkedSymbol }),
    }),
    {
      name: "chetak-ui-prefs",
      partialize: (state) => ({
        density: state.density,
        activeWorkspace: state.activeWorkspace,
      }),
    },
  ),
);
