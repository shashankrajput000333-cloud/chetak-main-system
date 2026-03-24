import api from "@/api/client";
import type {
  AttributionResponse,
  MonthlyPnLResponse,
  ByStrategyResponse,
  PerformanceData,
} from "@/types/analytics";

export const analyticsApi = {
  getAttribution: (startDate?: string, endDate?: string) =>
    api.get<AttributionResponse>("/analytics/attribution", {
      params: { start_date: startDate, end_date: endDate },
    }),
  getMonthlyPnL: () => api.get<MonthlyPnLResponse>("/analytics/monthly"),
  getByStrategy: () => api.get<ByStrategyResponse>("/analytics/by-strategy"),
  getPerformance: (period?: string) =>
    api.get<PerformanceData>("/analytics/performance", {
      params: { period },
    }),
};
