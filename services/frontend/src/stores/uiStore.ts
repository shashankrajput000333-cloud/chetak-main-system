import { create } from "zustand";
import { persist } from "zustand/middleware";

export type Density = "compact" | "normal" | "relaxed";

interface UIState {
  density: Density;
  activeWorkspace: string;
  linkedSymbol: string | null;
  colorBlind: boolean;
  reducedMotion: boolean;
  setDensity: (density: Density) => void;
  setActiveWorkspace: (name: string) => void;
  setLinkedSymbol: (symbol: string | null) => void;
  setColorBlind: (enabled: boolean) => void;
  setReducedMotion: (enabled: boolean) => void;
}

export const useUIStore = create<UIState>()(
  persist(
    (set) => ({
      density: "normal",
      activeWorkspace: "default",
      linkedSymbol: null,
      colorBlind: false,
      reducedMotion: false,
      setDensity: (density) => set({ density }),
      setActiveWorkspace: (activeWorkspace) => set({ activeWorkspace }),
      setLinkedSymbol: (linkedSymbol) => set({ linkedSymbol }),
      setColorBlind: (colorBlind) => set({ colorBlind }),
      setReducedMotion: (reducedMotion) => set({ reducedMotion }),
    }),
    {
      name: "chetak-ui-prefs",
      partialize: (state) => ({
        density: state.density,
        activeWorkspace: state.activeWorkspace,
        colorBlind: state.colorBlind,
        reducedMotion: state.reducedMotion,
      }),
    },
  ),
);
