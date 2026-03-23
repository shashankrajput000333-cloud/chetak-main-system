/**
 * TaskFeed — Right sidebar showing scrolling log of task executions.
 *
 * Displays timestamp + status icon + task name + duration.
 * Color-coded by status. Filter tabs: All | Completed | Failed | Skipped.
 */
import { useMemo, useState } from "react";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { ScrollArea } from "@/components/ui/scroll-area";
import { cn } from "@/lib/utils";
import { formatISTTime, formatDuration } from "@/lib/formatters";
import type { PipelineTaskRecord } from "@/hooks/queries/useSystem";
import {
  type TaskStatus,
  STATUS_COLORS,
  TASK_DEFINITIONS,
} from "./types";

interface TaskFeedProps {
  records: PipelineTaskRecord[];
}

type FeedFilter = "all" | "completed" | "failed" | "skipped";

function resolveStatus(record: PipelineTaskRecord): TaskStatus {
  const s = record.status.toLowerCase();
  if (s === "success" || s === "completed") return "completed";
  if (s === "failure" || s === "failed") return "failed";
  if (s === "started" || s === "running") return "running";
  if (s === "skipped") return "skipped";
  if (s === "revoked") return "revoked";
  return "pending";
}

const STATUS_ICONS: Record<TaskStatus, string> = {
  completed: "\u2713",
  failed: "\u2717",
  running: "\u25B6",
  skipped: "\u21B7",
  revoked: "\u2298",
  pending: "\u25CB",
};

/** Get short label for a task name from definitions */
function getShortLabel(taskName: string): string {
  const def = TASK_DEFINITIONS.find((d) => d.taskName === taskName);
  if (def) return def.label;
  // Fallback: extract last segment of task name
  const parts = taskName.split(".");
  return parts[parts.length - 1].replace(/_/g, " ");
}

export function TaskFeed({ records }: TaskFeedProps) {
  const [filter, setFilter] = useState<FeedFilter>("all");

  // Sort by timestamp descending (most recent first)
  const sortedRecords = useMemo(
    () => [...records].sort((a, b) => b.timestamp_ms - a.timestamp_ms),
    [records],
  );

  const filteredRecords = useMemo(() => {
    if (filter === "all") return sortedRecords;
    return sortedRecords.filter((r) => {
      const status = resolveStatus(r);
      if (filter === "completed") return status === "completed";
      if (filter === "failed") return status === "failed";
      if (filter === "skipped") return status === "skipped" || status === "revoked";
      return true;
    });
  }, [sortedRecords, filter]);

  const counts = useMemo(() => {
    let completed = 0;
    let failed = 0;
    let skipped = 0;
    for (const r of sortedRecords) {
      const s = resolveStatus(r);
      if (s === "completed") completed++;
      else if (s === "failed") failed++;
      else if (s === "skipped" || s === "revoked") skipped++;
    }
    return { completed, failed, skipped };
  }, [sortedRecords]);

  return (
    <div
      className={cn(
        "flex flex-col h-full",
        "bg-[var(--color-surface-1)] border-l border-[var(--color-surface-3)]",
      )}
      data-testid="task-feed"
    >
      {/* Header */}
      <div className="px-3 py-2 border-b border-[var(--color-surface-3)]">
        <div className="text-xs font-medium text-[var(--color-text-primary)]">
          Execution Feed
        </div>
      </div>

      {/* Filter Tabs */}
      <Tabs
        value={filter}
        onValueChange={(v) => setFilter(v as FeedFilter)}
        className="px-2 pt-2"
      >
        <TabsList className="h-7 w-full" variant="line">
          <TabsTrigger value="all" className="text-[10px] h-6" data-testid="feed-filter-all">
            All ({sortedRecords.length})
          </TabsTrigger>
          <TabsTrigger value="completed" className="text-[10px] h-6" data-testid="feed-filter-completed">
            Done ({counts.completed})
          </TabsTrigger>
          <TabsTrigger value="failed" className="text-[10px] h-6" data-testid="feed-filter-failed">
            Failed ({counts.failed})
          </TabsTrigger>
          <TabsTrigger value="skipped" className="text-[10px] h-6" data-testid="feed-filter-skipped">
            Skip ({counts.skipped})
          </TabsTrigger>
        </TabsList>

        <TabsContent value={filter} className="mt-0">
          {/* Keep this empty — filtering done below */}
        </TabsContent>
      </Tabs>

      {/* Feed entries */}
      <ScrollArea className="flex-1 mt-1">
        {filteredRecords.length === 0 ? (
          <div
            className="text-xs text-[var(--color-text-muted)] text-center py-6"
            data-testid="task-feed-empty"
          >
            No matching tasks
          </div>
        ) : (
          filteredRecords.map((record, idx) => {
            const status = resolveStatus(record);
            const durationSec = record.duration_ms / 1000;
            return (
              <div
                key={record.task_id || `${record.task_name}-${idx}`}
                className={cn(
                  "px-3 py-1.5 border-b border-[var(--color-surface-3)]",
                  "hover:bg-[rgba(255,255,255,0.03)]",
                )}
                data-testid={`feed-entry-${idx}`}
              >
                <div className="flex items-center gap-2">
                  {/* Status icon */}
                  <span
                    className="text-[10px] w-3 text-center shrink-0"
                    style={{ color: STATUS_COLORS[status] }}
                  >
                    {STATUS_ICONS[status]}
                  </span>

                  {/* Time */}
                  <span className="text-[10px] font-mono text-[var(--color-text-muted)] shrink-0 w-14">
                    {record.timestamp_ms > 0 ? formatISTTime(record.timestamp_ms) : "\u2014"}
                  </span>

                  {/* Task label */}
                  <span className="text-xs text-[var(--color-text-primary)] truncate flex-1">
                    {getShortLabel(record.task_name)}
                  </span>

                  {/* Duration */}
                  <span className="text-[10px] font-mono text-[var(--color-text-muted)] shrink-0">
                    {record.duration_ms > 0 ? formatDuration(durationSec) : ""}
                  </span>
                </div>

                {/* Error message (if failed) */}
                {status === "failed" && record.error && (
                  <div className="text-[10px] text-[var(--color-loss)] ml-5 mt-0.5 truncate" title={record.error}>
                    {record.error}
                  </div>
                )}
              </div>
            );
          })
        )}
      </ScrollArea>
    </div>
  );
}
