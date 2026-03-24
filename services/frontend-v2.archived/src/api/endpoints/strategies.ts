import api from "@/api/client";
import type { Strategy, StrategyMetrics, StrategyCreate, StrategyUpdate, StrategyVersion } from "@/types/strategy";

export const strategiesApi = {
  list: () => api.get<Strategy[]>("/strategies/"),
  get: (id: string) => api.get<Strategy>(`/strategies/${id}`),
  create: (data: StrategyCreate) => api.post<Strategy>("/strategies/", data),
  update: (id: string, data: StrategyUpdate) => api.patch<Strategy>(`/strategies/${id}`, data),
  enable: (id: string) => api.post<Strategy>(`/strategies/${id}/enable`),
  disable: (id: string) => api.post<Strategy>(`/strategies/${id}/disable`),
  metrics: (id: string) => api.get<StrategyMetrics>(`/strategies/${id}/metrics`),
  versions: (id: string) => api.get<StrategyVersion[]>(`/strategies/${id}/versions`),
  delete: (id: string) => api.delete(`/strategies/${id}`),
};
