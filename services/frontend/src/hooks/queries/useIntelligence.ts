import { useQuery } from "@tanstack/react-query";
import api from "@/api/client";

/** Strategy leaderboard */
export function useLeaderboard() {
  return useQuery({
    queryKey: ["intelligence", "leaderboard"],
    queryFn: () =>
      api.get("/intelligence/leaderboard").then((r) => r.data),
    refetchInterval: 30_000,
  });
}

/** Capital allocation summary */
export function useAllocation() {
  return useQuery({
    queryKey: ["intelligence", "allocation"],
    queryFn: () =>
      api.get("/intelligence/allocation").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** ML model comparison */
export function useMLComparison() {
  return useQuery({
    queryKey: ["intelligence", "ml-comparison"],
    queryFn: () =>
      api.get("/intelligence/ml-comparison").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** AutoPilot log entries */
export function useAutoPilotLog() {
  return useQuery({
    queryKey: ["intelligence", "autopilot-log"],
    queryFn: () =>
      api.get("/intelligence/autopilot-log").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** AutoPilot config */
export function useAutoPilotConfig() {
  return useQuery({
    queryKey: ["intelligence", "config"],
    queryFn: () =>
      api.get("/intelligence/config").then((r) => r.data),
  });
}
