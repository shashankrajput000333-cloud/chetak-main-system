/**
 * TaskNode — Custom React Flow node representing a Celery task.
 *
 * Displays: task label, scheduled time, last run status (color-coded),
 * duration. Pulse animation when status = "running".
 */
import { memo } from "react";
import { Handle, Position, type NodeProps } from "@xyflow/react";
import { cn } from "@/lib/utils";
import { formatDuration } from "@/lib/formatters";
import {
  type TaskStatus,
  STATUS_COLORS,
  STATUS_BG_COLORS,
} from "./types";

export interface TaskNodeData {
  label: string;
  schedule: string;
  status: TaskStatus;
  durationMs: number;
  queue: string;
  taskName: string;
  [key: string]: unknown;
}

const STATUS_LABELS: Record<TaskStatus, string> = {
  completed: "Done",
  failed: "Failed",
  running: "Running",
  skipped: "Skipped",
  revoked: "Revoked",
  pending: "Pending",
};

function TaskNodeComponent({ data, selected }: NodeProps) {
  const nodeData = data as unknown as TaskNodeData;
  const status = nodeData.status ?? "pending";
  const durationMs = nodeData.durationMs ?? 0;
  const durationSec = durationMs / 1000;

  return (
    <div
      className={cn(
        "rounded-lg border px-3 py-2 min-w-[140px] max-w-[180px]",
        "transition-all duration-150",
        selected && "ring-2 ring-[var(--color-primary)] ring-offset-1 ring-offset-[var(--color-background)]",
        status === "running" && "animate-pulse",
      )}
      style={{
        backgroundColor: STATUS_BG_COLORS[status],
        borderColor: STATUS_COLORS[status],
      }}
      data-testid={`task-node-${nodeData.taskName}`}
    >
      <Handle
        type="target"
        position={Position.Left}
        className="!w-2 !h-2 !bg-[var(--color-text-muted)] !border-none"
      />

      {/* Task label */}
      <div
        className="text-xs font-medium text-[var(--color-text-primary)] truncate"
        title={nodeData.label}
      >
        {nodeData.label}
      </div>

      {/* Schedule time */}
      <div className="text-[10px] text-[var(--color-text-secondary)] font-mono mt-0.5">
        {nodeData.schedule}
      </div>

      {/* Status + Duration row */}
      <div className="flex items-center justify-between mt-1.5 gap-2">
        <span
          className="text-[10px] font-medium"
          style={{ color: STATUS_COLORS[status] }}
          data-testid={`task-status-${nodeData.taskName}`}
        >
          {STATUS_LABELS[status]}
        </span>
        <span className="text-[10px] font-mono text-[var(--color-text-muted)]">
          {durationMs > 0 ? formatDuration(durationSec) : "\u2014"}
        </span>
      </div>

      <Handle
        type="source"
        position={Position.Right}
        className="!w-2 !h-2 !bg-[var(--color-text-muted)] !border-none"
      />
    </div>
  );
}

export const TaskNode = memo(TaskNodeComponent);
