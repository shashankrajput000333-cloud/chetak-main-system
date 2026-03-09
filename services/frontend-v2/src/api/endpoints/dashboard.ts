import api from "@/api/client";
import type { DashboardSummary } from "@/types/api";

export const dashboardApi = {
  getSummary: () => api.get<DashboardSummary>("/dashboard/summary"),
};
