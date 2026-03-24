import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { Density } from "@/types/ui";

interface UIState {
  density: Density;
  linkedSymbol: string | null;
  setDensity: (density: Density) => void;
  setLinkedSymbol: (symbol: string | null) => void;
}

export const useUIStore = create<UIState>()(
  persist(
    (set) => ({
      density: "normal",
      linkedSymbol: null,
      setDensity: (density) => {
        document.documentElement.setAttribute("data-density", density);
        set({ density });
      },
      setLinkedSymbol: (linkedSymbol) => set({ linkedSymbol }),
    }),
    {
      name: "chetak-v2-ui",
      partialize: (state) => ({ density: state.density }),
      onRehydrateStorage: () => (state) => {
        if (state?.density) {
          document.documentElement.setAttribute("data-density", state.density);
        }
      },
    }
  )
);
