/**
 * PipelineDAG — React Flow canvas showing Celery tasks as nodes in a DAG.
 *
 * Tasks are arranged in columns by group (pre-market, market hours, etc.).
 * Edges show dependencies between tasks. Nodes are color-coded by
 * execution status from the pipeline-status API.
 */
import { useMemo, useCallback } from "react";
import {
  ReactFlow,
  ReactFlowProvider,
  type Node,
  type Edge,
  type NodeTypes,
  type NodeMouseHandler,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import type { PipelineTaskRecord } from "@/hooks/queries/useSystem";
import { TaskNode, type TaskNodeData } from "./TaskNode";
import {
  type TaskDefinition,
  type TaskStatus,
  type TaskGroup,
  TASK_DEFINITIONS,
  GROUP_COLORS,
} from "./types";

interface PipelineDAGProps {
  records: PipelineTaskRecord[];
  onTaskClick: (taskName: string) => void;
}

const nodeTypes: NodeTypes = {
  taskNode: TaskNode,
};

/** Map a task group to an X position (column offset). */
const GROUP_X_POSITIONS: Record<TaskGroup, number> = {
  pre_market: 0,
  market_hours: 280,
  post_market: 560,
  evening: 840,
  maintenance: 1120,
};

/** Resolve status from API records for a given task name. */
function resolveTaskStatus(
  taskName: string,
  recordsByTask: Map<string, PipelineTaskRecord[]>,
): { status: TaskStatus; durationMs: number } {
  const records = recordsByTask.get(taskName);
  if (!records || records.length === 0) {
    return { status: "pending", durationMs: 0 };
  }

  // Use the most recent record
  const sorted = [...records].sort((a, b) => b.timestamp_ms - a.timestamp_ms);
  const latest = sorted[0];
  const s = latest.status.toLowerCase();

  let status: TaskStatus = "pending";
  if (s === "success" || s === "completed") status = "completed";
  else if (s === "failure" || s === "failed") status = "failed";
  else if (s === "started" || s === "running") status = "running";
  else if (s === "skipped") status = "skipped";
  else if (s === "revoked") status = "revoked";

  return { status, durationMs: latest.duration_ms };
}

/** Group tasks by their group field and arrange vertically within each column. */
function buildNodes(
  definitions: TaskDefinition[],
  recordsByTask: Map<string, PipelineTaskRecord[]>,
): Node[] {
  const groupCounts: Record<TaskGroup, number> = {
    pre_market: 0,
    market_hours: 0,
    post_market: 0,
    evening: 0,
    maintenance: 0,
  };

  return definitions.map((def) => {
    const yIndex = groupCounts[def.group]++;
    const { status, durationMs } = resolveTaskStatus(def.taskName, recordsByTask);

    const nodeData: TaskNodeData = {
      label: def.label,
      schedule: def.schedule,
      status,
      durationMs,
      queue: def.queue,
      taskName: def.taskName,
    };

    return {
      id: def.taskName,
      type: "taskNode",
      position: {
        x: GROUP_X_POSITIONS[def.group],
        y: yIndex * 80 + 40,
      },
      data: nodeData,
    };
  });
}

/** Build edges from task dependency definitions. */
function buildEdges(definitions: TaskDefinition[]): Edge[] {
  const edges: Edge[] = [];
  for (const def of definitions) {
    for (const dep of def.dependsOn) {
      edges.push({
        id: `${dep}->${def.taskName}`,
        source: dep,
        target: def.taskName,
        type: "smoothstep",
        animated: true,
        style: {
          stroke: GROUP_COLORS[def.group],
          strokeWidth: 1.5,
          opacity: 0.6,
        },
      });
    }
  }
  return edges;
}

function PipelineDAGInner({ records, onTaskClick }: PipelineDAGProps) {
  // Build a lookup: taskName -> records[]
  const recordsByTask = useMemo(() => {
    const map = new Map<string, PipelineTaskRecord[]>();
    for (const r of records) {
      const existing = map.get(r.task_name) ?? [];
      existing.push(r);
      map.set(r.task_name, existing);
    }
    return map;
  }, [records]);

  const nodes = useMemo(
    () => buildNodes(TASK_DEFINITIONS, recordsByTask),
    [recordsByTask],
  );

  const edges = useMemo(() => buildEdges(TASK_DEFINITIONS), []);

  const handleNodeClick: NodeMouseHandler = useCallback(
    (_event, node) => {
      onTaskClick(node.id);
    },
    [onTaskClick],
  );

  return (
    <div
      className="h-full w-full rounded-lg overflow-hidden border border-[var(--color-surface-3)] bg-[var(--color-background)]"
      data-testid="pipeline-dag"
    >
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        onNodeClick={handleNodeClick}
        fitView
        fitViewOptions={{ padding: 0.2 }}
        minZoom={0.3}
        maxZoom={1.5}
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={true}
        panOnDrag={true}
        zoomOnScroll={true}
        className="bg-[var(--color-background)]"
        proOptions={{ hideAttribution: true }}
      >
        {/* Group column labels */}
        <GroupLabels />
      </ReactFlow>
    </div>
  );
}

/** Render column group header labels using React Flow's Panel-like absolute positioning. */
function GroupLabels() {
  return (
    <div className="absolute top-2 left-0 right-0 flex pointer-events-none z-10" data-testid="dag-group-labels">
      {Object.entries(GROUP_X_POSITIONS).map(([group, _x]) => {
        const g = group as TaskGroup;
        const labels: Record<TaskGroup, string> = {
          pre_market: "Pre-Market",
          market_hours: "Market Hours",
          post_market: "Post-Market",
          evening: "Evening",
          maintenance: "Maintenance",
        };
        return (
          <div
            key={g}
            className="text-[10px] font-semibold uppercase tracking-wider px-2"
            style={{ color: GROUP_COLORS[g], opacity: 0.7 }}
          >
            {labels[g]}
          </div>
        );
      })}
    </div>
  );
}

export function PipelineDAG(props: PipelineDAGProps) {
  return (
    <ReactFlowProvider>
      <PipelineDAGInner {...props} />
    </ReactFlowProvider>
  );
}
