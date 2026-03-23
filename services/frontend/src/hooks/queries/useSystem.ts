import { useQuery } from "@tanstack/react-query";
import api from "@/api/client";

/** System health check */
export function useSystemHealth() {
  return useQuery({
    queryKey: ["system", "health"],
    queryFn: () => api.get("/system/health").then((r) => r.data),
    refetchInterval: 10_000,
  });
}

/** Autonomous readiness status */
export function useReadinessStatus() {
  return useQuery({
    queryKey: ["autonomous", "readiness"],
    queryFn: () =>
      api.get("/autonomous/readiness-status").then((r) => r.data),
    refetchInterval: 30_000,
  });
}

/** Autonomous training status */
export function useTrainingStatus() {
  return useQuery({
    queryKey: ["autonomous", "training-status"],
    queryFn: () =>
      api.get("/autonomous/training-status").then((r) => r.data),
    refetchInterval: 30_000,
  });
}

/** Autonomous battle plan */
export function useBattlePlan() {
  return useQuery({
    queryKey: ["autonomous", "battle-plan"],
    queryFn: () =>
      api.get("/autonomous/battle-plan").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** Autonomous report card */
export function useReportCard() {
  return useQuery({
    queryKey: ["autonomous", "report-card"],
    queryFn: () =>
      api.get("/autonomous/report-card").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** Autonomous learning log */
export function useLearningLog() {
  return useQuery({
    queryKey: ["autonomous", "learning-log"],
    queryFn: () =>
      api.get("/autonomous/learning-log").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** Autonomous model list */
export function useAutonomousModels() {
  return useQuery({
    queryKey: ["autonomous", "models"],
    queryFn: () => api.get("/autonomous/models").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** Autonomous data status */
export function useDataStatus() {
  return useQuery({
    queryKey: ["autonomous", "data-status"],
    queryFn: () =>
      api.get("/autonomous/data-status").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

// ── Pipeline Status ───────────────────────────────────────────

export interface PipelineTaskRecord {
  task_name: string;
  task_id: string;
  status: string;
  timestamp_ms: number;
  duration_ms: number;
  result_summary: Record<string, unknown>;
  error: string | null;
  skip_reason: string | null;
}

export interface PipelineSummary {
  total: number;
  completed: number;
  failed: number;
  skipped: number;
  revoked: number;
}

export interface PipelineStatusResponse {
  date: string;
  tasks: PipelineTaskRecord[];
  summary: PipelineSummary;
}

/** Pipeline task execution status for a given date */
export function usePipelineStatus(date: string) {
  return useQuery<PipelineStatusResponse>({
    queryKey: ["system", "pipeline-status", date],
    queryFn: () =>
      api
        .get("/system/pipeline-status", { params: { date } })
        .then((r) => r.data),
    refetchInterval: 30_000,
  });
}
