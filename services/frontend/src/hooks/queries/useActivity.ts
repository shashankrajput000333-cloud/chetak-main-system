/**
 * Activity event feed — fetches real events from audit_log API.
 *
 * Sprint 5: Replaces hardcoded DEMO_EVENTS in Activity.tsx.
 * Falls back to empty array if API unreachable.
 */
import { useQuery } from "@tanstack/react-query";
import api from "@/api/client";

export interface ActivityEvent {
  id: string;
  timestamp: number;
  type: string;
  category: "signal" | "order" | "risk" | "system";
  severity: "info" | "warn" | "error" | "critical";
  source: string;
  description: string;
  status: "success" | "warning" | "error" | "pending";
  meta?: Record<string, string>;
}

/** Map audit_log row to ActivityEvent format. */
function mapAuditToActivity(row: Record<string, unknown>): ActivityEvent {
  const action = String(row.action ?? "");
  const resource = String(row.resource ?? "");

  // Classify by action keyword
  let category: ActivityEvent["category"] = "system";
  let type = action;
  if (action.includes("signal") || action.includes("strategy")) category = "signal";
  else if (action.includes("order") || action.includes("fill") || action.includes("trade")) category = "order";
  else if (action.includes("risk") || action.includes("kill") || action.includes("halt")) category = "risk";

  let severity: ActivityEvent["severity"] = "info";
  if (action.includes("error") || action.includes("reject")) severity = "error";
  else if (action.includes("warn") || action.includes("halt")) severity = "warn";
  else if (action.includes("kill")) severity = "critical";

  return {
    id: String(row.id ?? Math.random()),
    timestamp: row.created_at ? new Date(String(row.created_at)).getTime() : Date.now(),
    type,
    category,
    severity,
    source: String(row.user_id ?? "system"),
    description: `${action} on ${resource}`,
    status: severity === "error" ? "error" : "success",
    meta: row.changes ? { details: JSON.stringify(row.changes).slice(0, 200) } : undefined,
  };
}

export function useActivityEvents(limit = 100) {
  return useQuery<ActivityEvent[]>({
    queryKey: ["activity-events", limit],
    queryFn: async () => {
      const { data } = await api.get("/audit-log/", { params: { limit } });
      const rows = Array.isArray(data) ? data : data?.entries ?? data?.data ?? [];
      return rows.map(mapAuditToActivity);
    },
    refetchInterval: 10_000, // 10s refresh
    staleTime: 5_000,
    placeholderData: [],
  });
}
