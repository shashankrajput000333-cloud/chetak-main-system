import { useQuery } from "@tanstack/react-query";
import api from "@/api/client";

/** Dashboard summary — KPIs, equity, positions, orders snapshot */
export function useDashboardSummary() {
  return useQuery({
    queryKey: ["dashboard", "summary"],
    queryFn: () => api.get("/dashboard/summary").then((r) => r.data),
    refetchInterval: 5_000,
  });
}
