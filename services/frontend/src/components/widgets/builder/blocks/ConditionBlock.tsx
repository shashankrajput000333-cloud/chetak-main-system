/**
 * ConditionBlock — Custom React Flow node for condition logic.
 *
 * Blue-themed node with input/output handles.
 * Shows condition label and abbreviated parameters.
 */
import { memo } from "react";
import { Handle, Position, type NodeProps, type Node } from "@xyflow/react";
import type { BuilderNodeData } from "../types";
import { CATEGORY_COLORS } from "../blockDefinitions";
import { cn } from "@/lib/utils";

type ConditionNode = Node<BuilderNodeData, "condition">;

function ConditionBlockComponent({ data, selected }: NodeProps<ConditionNode>) {
  const colors = CATEGORY_COLORS.condition;

  // Build summary from params
  const paramSummary = Object.entries(data.params)
    .map(([k, v]) => `${k}: ${v}`)
    .join(", ");

  return (
    <div
      data-testid="block-condition"
      className={cn(
        "min-w-[160px] rounded-lg border-2 transition-all duration-150",
        selected && "ring-2 ring-[var(--color-primary)] ring-offset-1 ring-offset-[var(--color-background)]",
      )}
      style={{
        backgroundColor: colors.bg,
        borderColor: selected ? "var(--color-primary)" : colors.border,
      }}
    >
      {/* Header */}
      <div
        className="px-3 py-1.5 rounded-t-md text-xs font-semibold uppercase tracking-wider"
        style={{ color: colors.text }}
      >
        Condition
      </div>

      {/* Body */}
      <div className="px-3 py-2 bg-[var(--color-surface-1)] rounded-b-md">
        <div className="text-sm font-medium text-[var(--color-text-primary)]">
          {data.label}
        </div>
        {paramSummary && (
          <div className="text-[10px] font-mono text-[var(--color-text-muted)] mt-1 truncate max-w-[180px]">
            {paramSummary}
          </div>
        )}
      </div>

      {/* Handles */}
      <Handle
        type="target"
        position={Position.Left}
        className="!w-2.5 !h-2.5 !border-2"
        style={{ backgroundColor: colors.handle, borderColor: "var(--color-surface-1)" }}
      />
      <Handle
        type="source"
        position={Position.Right}
        className="!w-2.5 !h-2.5 !border-2"
        style={{ backgroundColor: colors.handle, borderColor: "var(--color-surface-1)" }}
      />
    </div>
  );
}

export const ConditionBlock = memo(ConditionBlockComponent);
