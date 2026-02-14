import { create } from "zustand";
import type { Strategy, OrchestratorStatus } from "../lib/types";

interface StrategyStoreState {
  strategies: Strategy[];
  orchestratorStatus: OrchestratorStatus | null;
  setStrategies: (strategies: Strategy[]) => void;
  setOrchestratorStatus: (status: OrchestratorStatus | null) => void;
}

export const useStrategyStore = create<StrategyStoreState>((set) => ({
  strategies: [],
  orchestratorStatus: null,

  setStrategies: (strategies: Strategy[]) => set({ strategies }),
  setOrchestratorStatus: (status: OrchestratorStatus | null) =>
    set({ orchestratorStatus: status }),
}));
