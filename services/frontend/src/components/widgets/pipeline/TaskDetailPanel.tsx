/**
 * TaskDetailPanel — Bottom sheet showing detailed history for a selected task.
 *
 * Displays: task name, queue, schedule, last N runs with timestamp/status/
 * duration/result summary. If failed: error message. If skipped: reason.
 */
import { AnimatePresence, motion } from "motion/react";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { formatISTTime, formatISTDate, formatDuration } from "@/lib/formatters";
import type { PipelineTaskRecord } from "@/hooks/queries/useSystem";
import {
  type TaskDefinition,
  type TaskStatus,
  STATUS_COLORS,
  STATUS_BG_COLORS,
} from "./types";

interface TaskDetailPanelProps {
  /** Static task definition */
  definition: TaskDefinition | null;
  /** Matching execution records from API */
  records: PipelineTaskRecord[];
  /** Close handler */
  onClose: () => void;
}

function getTaskStatus(record: PipelineTaskRecord): TaskStatus {
  const s = record.status.toLowerCase();
  if (s === "success" || s === "completed") return "completed";
  if (s === "failure" || s === "failed") return "failed";
  if (s === "started" || s === "running") return "running";
  if (s === "skipped") return "skipped";
  if (s === "revoked") return "revoked";
  return "pending";
}

function formatResultSummary(summary: Record<string, unknown>): string {
  if (!summary || Object.keys(summary).length === 0) return "\u2014";
  return Object.entries(summary)
    .map(([k, v]) => `${k}: ${String(v)}`)
    .join(", ");
}

export function TaskDetailPanel({
  definition,
  records,
  onClose,
}: TaskDetailPanelProps) {
  // Sort records by timestamp descending (most recent first), show last 5
  const sortedRecords = [...records]
    .sort((a, b) => b.timestamp_ms - a.timestamp_ms)
    .slice(0, 5);

  return (
    <AnimatePresence>
      {definition && (
        <motion.div
          initial={{ y: "100%", opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          exit={{ y: "100%", opacity: 0 }}
          transition={{ duration: 0.25, ease: "easeOut" }}
          className={cn(
            "border-t border-[var(--color-surface-3)]",
            "bg-[var(--color-surface-1)]",
            "h-[240px] flex flex-col",
          )}
          data-testid="task-detail-panel"
        >
          {/* Header */}
          <div className="flex items-center justify-between px-4 py-2 border-b border-[var(--color-surface-3)]">
            <div className="flex items-center gap-3">
              <span className="text-sm font-medium text-[var(--color-text-primary)]">
                {definition.label}
              </span>
              <Badge variant="outline" className="text-[10px]">
                {definition.queue}
              </Badge>
              <span className="text-[10px] font-mono text-[var(--color-text-muted)]">
                {definition.schedule}
              </span>
            </div>
            <Button
              variant="ghost"
              size="sm"
              onClick={onClose}
              className="text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] h-6 px-2 text-xs"
              data-testid="task-detail-close"
            >
              Close
            </Button>
          </div>

          {/* Run History */}
          <ScrollArea className="flex-1">
            <div className="px-4 py-2">
              {sortedRecords.length === 0 ? (
                <div
                  className="text-xs text-[var(--color-text-muted)] text-center py-4"
                  data-testid="task-detail-empty"
                >
                  No execution records for this task today
                </div>
              ) : (
                <table className="w-full text-xs" data-testid="task-detail-table">
                  <thead>
                    <tr className="text-[var(--color-text-muted)] text-[10px] uppercase tracking-wider">
                      <th className="text-left py-1 font-medium">Time</th>
                      <th className="text-left py-1 font-medium">Status</th>
                      <th className="text-right py-1 font-medium">Duration</th>
                      <th className="text-left py-1 pl-4 font-medium">Result</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sortedRecords.map((record, idx) => {
                      const status = getTaskStatus(record);
                      return (
                        <tr
                          key={record.task_id || idx}
                          className="border-b border-[var(--color-surface-3)] last:border-b-0"
                          data-testid={`task-run-${idx}`}
                        >
                          <td className="py-1.5 font-mono text-[var(--color-text-secondary)]">
                            {record.timestamp_ms > 0
                              ? `${formatISTDate(record.timestamp_ms)} ${formatISTTime(record.timestamp_ms)}`
                              : "\u2014"}
                          </td>
                          <td className="py-1.5">
                            <span
                              className="inline-block px-1.5 py-0.5 rounded text-[10px] font-medium"
                              style={{
                                color: STATUS_COLORS[status],
                                backgroundColor: STATUS_BG_COLORS[status],
                              }}
                            >
                              {status}
                            </span>
                          </td>
                          <td className="py-1.5 text-right font-mono text-[var(--color-text-secondary)]">
                            {record.duration_ms > 0
                              ? formatDuration(record.duration_ms / 1000)
                              : "\u2014"}
                          </td>
                          <td className="py-1.5 pl-4 text-[var(--color-text-muted)] max-w-[300px] truncate">
                            {record.error ? (
                              <span
                                className="text-[var(--color-loss)]"
                                title={record.error}
                              >
                                {record.error}
                              </span>
                            ) : record.skip_reason ? (
                              <span className="text-[#3b82f6]" title={record.skip_reason}>
                                {record.skip_reason}
                              </span>
                            ) : (
                              formatResultSummary(record.result_summary)
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              )}
            </div>
          </ScrollArea>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
