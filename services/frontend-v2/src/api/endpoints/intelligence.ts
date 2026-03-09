import api from "@/api/client";
import type {
  LeaderboardEntry,
  AllocationEntry,
  MLComparison,
  AutopilotLogEntry,
  AutopilotConfig,
} from "@/types/intelligence";

export const intelligenceApi = {
  getLeaderboard: () => api.get<LeaderboardEntry[]>("/intelligence/leaderboard/"),
  getAllocation: () => api.get<AllocationEntry[]>("/intelligence/allocation/"),
  getMLComparison: () => api.get<MLComparison>("/intelligence/ml-comparison"),
  getAutopilotLog: (page = 1) =>
    api.get<AutopilotLogEntry[]>("/intelligence/autopilot-log/", { params: { page } }),
  override: (strategyId: string, enabled: boolean) =>
    api.post("/intelligence/override", { strategy_id: strategyId, enabled }),
  getConfig: () => api.get<AutopilotConfig>("/intelligence/config"),
  updateConfig: (data: Partial<AutopilotConfig>) =>
    api.put<AutopilotConfig>("/intelligence/config", data),
};
