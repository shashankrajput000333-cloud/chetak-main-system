/**
 * VisualBuilder — React Flow canvas with drag-drop node builder.
 *
 * Three-panel layout:
 * - Left sidebar: Block palette (conditions, actions, exits)
 * - Center: React Flow canvas
 * - Bottom bar: Compile button and validation messages
 *
 * Users drag blocks from the palette onto the canvas, connect them
 * with edges, and click "Compile to Strategy" to generate a config.
 */
import {
  useState,
  useCallback,
  useRef,
  useMemo,
  type DragEvent,
} from "react";
import {
  ReactFlow,
  ReactFlowProvider,
  useNodesState,
  useEdgesState,
  addEdge,
  type Connection,
  type Node,
  type Edge,
  type NodeTypes,
  type ReactFlowInstance,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { useBuilderStore } from "./useBuilderStore";
import {
  CONDITION_BLOCKS,
  ACTION_BLOCKS,
  EXIT_BLOCKS,
  CATEGORY_COLORS,
  getBlockDefinition,
} from "./blockDefinitions";
import { compileFlow, validateFlow } from "./compileFlow";
import { ConditionBlock } from "./blocks/ConditionBlock";
import { ActionBlock } from "./blocks/ActionBlock";
import { ExitBlock } from "./blocks/ExitBlock";
import type { BlockDefinition, BuilderNodeData } from "./types";

// ── Node type registry for React Flow ─────────────────────

const nodeTypes: NodeTypes = {
  condition: ConditionBlock,
  action: ActionBlock,
  exit: ExitBlock,
};

// ── Block Palette Item ────────────────────────────────────

function PaletteItem({ block }: { block: BlockDefinition }) {
  const colors = CATEGORY_COLORS[block.category];

  const onDragStart = useCallback(
    (event: DragEvent<HTMLDivElement>) => {
      event.dataTransfer.setData("application/reactflow-block", JSON.stringify(block));
      event.dataTransfer.effectAllowed = "move";
    },
    [block],
  );

  return (
    <div
      draggable
      onDragStart={onDragStart}
      className={cn(
        "px-3 py-2 rounded-md cursor-grab active:cursor-grabbing",
        "border border-transparent transition-all duration-100",
        "hover:border-[var(--color-surface-4)]",
      )}
      style={{ backgroundColor: colors.bg }}
      data-testid={`palette-${block.type}`}
    >
      <div className="text-xs font-medium" style={{ color: colors.text }}>
        {block.label}
      </div>
      <div className="text-[10px] text-[var(--color-text-muted)] mt-0.5">
        {block.description}
      </div>
    </div>
  );
}

// ── Parameter Editor Panel ────────────────────────────────

function ParameterEditor({
  node,
  onParamChange,
}: {
  node: Node<BuilderNodeData> | null;
  onParamChange: (nodeId: string, key: string, value: string | number) => void;
}) {
  if (!node) {
    return (
      <div className="p-4 text-xs text-[var(--color-text-muted)] text-center">
        Select a block to edit parameters
      </div>
    );
  }

  const def = getBlockDefinition(node.data.blockType);
  if (!def) return null;

  return (
    <div className="p-3 space-y-3" data-testid="param-editor">
      <div className="text-xs font-medium text-[var(--color-text-primary)]">
        {node.data.label} Parameters
      </div>
      {def.params.map((param) => {
        const currentValue = node.data.params[param.key] ?? param.defaultValue;
        return (
          <div key={param.key}>
            <label className="text-[10px] text-[var(--color-text-secondary)] mb-1 block">
              {param.label}
            </label>
            {param.type === "select" ? (
              <select
                value={String(currentValue)}
                onChange={(e) => onParamChange(node.id, param.key, e.target.value)}
                className={cn(
                  "w-full h-8 px-2 text-xs rounded-md",
                  "bg-[var(--color-surface-2)] border border-[var(--color-surface-3)]",
                  "text-[var(--color-text-primary)]",
                  "focus:outline-none focus:border-[var(--color-primary)]",
                )}
                data-testid={`param-${param.key}`}
              >
                {param.options?.map((opt) => (
                  <option key={opt} value={opt}>
                    {opt}
                  </option>
                ))}
              </select>
            ) : (
              <Input
                type="number"
                value={String(currentValue)}
                min={param.min}
                max={param.max}
                step={param.step}
                onChange={(e) => {
                  const val = param.type === "number" ? parseFloat(e.target.value) : e.target.value;
                  if (!isNaN(val as number)) {
                    onParamChange(node.id, param.key, val);
                  }
                }}
                className="h-8 text-xs bg-[var(--color-surface-2)] border-[var(--color-surface-3)]"
                data-testid={`param-${param.key}`}
              />
            )}
          </div>
        );
      })}
    </div>
  );
}

// ── Main Visual Builder ───────────────────────────────────

let nodeIdCounter = 0;

function VisualBuilderInner() {
  const [nodes, setNodes, onNodesChange] = useNodesState<Node>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [reactFlowInstance, setReactFlowInstance] = useState<ReactFlowInstance | null>(null);
  const wrapperRef = useRef<HTMLDivElement>(null);

  const selectedNodeId = useBuilderStore((s) => s.selectedNodeId);
  const setSelectedNodeId = useBuilderStore((s) => s.setSelectedNodeId);
  const validation = useBuilderStore((s) => s.validation);
  const setValidation = useBuilderStore((s) => s.setValidation);
  const setParsedStrategy = useBuilderStore((s) => s.setParsedStrategy);

  // Find currently selected node (cast to typed node)
  const selectedNode = useMemo(
    () => (nodes.find((n) => n.id === selectedNodeId) as Node<BuilderNodeData> | undefined) ?? null,
    [nodes, selectedNodeId],
  );

  // Handle new connections
  const onConnect = useCallback(
    (connection: Connection) => {
      setEdges((eds) => addEdge({
        ...connection,
        type: "smoothstep",
        animated: true,
        style: { stroke: "var(--color-primary)", strokeWidth: 2 },
      }, eds));
    },
    [setEdges],
  );

  // Handle node selection
  const onNodeClick = useCallback(
    (_: React.MouseEvent, node: Node) => {
      setSelectedNodeId(node.id);
    },
    [setSelectedNodeId],
  );

  // Handle canvas click (deselect)
  const onPaneClick = useCallback(() => {
    setSelectedNodeId(null);
  }, [setSelectedNodeId]);

  // Handle drop from palette
  const onDrop = useCallback(
    (event: DragEvent<HTMLDivElement>) => {
      event.preventDefault();
      const blockJson = event.dataTransfer.getData("application/reactflow-block");
      if (!blockJson || !reactFlowInstance) return;

      const block: BlockDefinition = JSON.parse(blockJson);

      // Calculate drop position
      const bounds = wrapperRef.current?.getBoundingClientRect();
      if (!bounds) return;

      const position = reactFlowInstance.screenToFlowPosition({
        x: event.clientX - bounds.left,
        y: event.clientY - bounds.top,
      });

      // Build default params
      const params: Record<string, number | string> = {};
      for (const p of block.params) {
        params[p.key] = p.defaultValue;
      }

      const newNode: Node = {
        id: `block_${++nodeIdCounter}`,
        type: block.category,
        position,
        data: {
          blockType: block.type,
          category: block.category,
          label: block.label,
          params,
        },
      };

      setNodes((nds) => [...nds, newNode]);
    },
    [reactFlowInstance, setNodes],
  );

  const onDragOver = useCallback((event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
  }, []);

  // Handle parameter change from editor
  const onParamChange = useCallback(
    (nodeId: string, key: string, value: string | number) => {
      setNodes((nds) =>
        nds.map((n) => {
          if (n.id !== nodeId) return n;
          const data = n.data as BuilderNodeData;
          return {
            ...n,
            data: {
              ...data,
              params: { ...data.params, [key]: value },
            },
          };
        }),
      );
    },
    [setNodes],
  );

  // Compile flow to strategy
  const handleCompile = useCallback(() => {
    const typedNodes = nodes as Node<BuilderNodeData>[];
    const val = validateFlow(typedNodes, edges);
    setValidation(val);

    if (val.valid) {
      const compiled = compileFlow(typedNodes, edges);
      if (compiled) {
        // Convert compiled strategy to ParsedStrategy for the preview
        setParsedStrategy({
          type: compiled.type,
          name: compiled.name,
          params: compiled.params,
          indicators: compiled.conditions.map((c) => c.indicator),
          regimeAffinity: {
            TRENDING_UP: 0.6,
            TRENDING_DOWN: 0.4,
            LOW_VOL: 0.5,
            HIGH_VOL: 0.5,
            CRISIS: 0.2,
          },
        });
      }
    }
  }, [nodes, edges, setValidation, setParsedStrategy]);

  return (
    <div className="flex gap-3 h-[calc(100vh-280px)] min-h-[400px]" data-testid="visual-builder">
      {/* Left sidebar: Block palette */}
      <div
        className={cn(
          "w-56 flex-shrink-0 rounded-lg overflow-y-auto",
          "bg-[var(--color-surface-1)] border border-[var(--color-surface-3)]",
        )}
        data-testid="block-palette"
      >
        <div className="p-3 space-y-4">
          {/* Conditions */}
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--color-info)] mb-2">
              Conditions
            </div>
            <div className="space-y-1">
              {CONDITION_BLOCKS.map((block) => (
                <PaletteItem key={block.type} block={block} />
              ))}
            </div>
          </div>

          {/* Actions */}
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--color-profit)] mb-2">
              Actions
            </div>
            <div className="space-y-1">
              {ACTION_BLOCKS.map((block) => (
                <PaletteItem key={block.type} block={block} />
              ))}
            </div>
          </div>

          {/* Exits */}
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--color-loss)] mb-2">
              Exits
            </div>
            <div className="space-y-1">
              {EXIT_BLOCKS.map((block) => (
                <PaletteItem key={block.type} block={block} />
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Center: React Flow canvas */}
      <div
        ref={wrapperRef}
        className={cn(
          "flex-1 rounded-lg overflow-hidden",
          "bg-[var(--color-background)] border border-[var(--color-surface-3)]",
        )}
      >
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onConnect={onConnect}
          onNodeClick={onNodeClick}
          onPaneClick={onPaneClick}
          onDrop={onDrop}
          onDragOver={onDragOver}
          onInit={setReactFlowInstance}
          nodeTypes={nodeTypes}
          fitView
          deleteKeyCode={["Backspace", "Delete"]}
          className="bg-[var(--color-background)]"
          data-testid="react-flow-canvas"
        />
      </div>

      {/* Right sidebar: Parameter editor */}
      <div
        className={cn(
          "w-56 flex-shrink-0 rounded-lg overflow-y-auto",
          "bg-[var(--color-surface-1)] border border-[var(--color-surface-3)]",
        )}
        data-testid="param-panel"
      >
        <ParameterEditor node={selectedNode} onParamChange={onParamChange} />
      </div>

      {/* Bottom bar: Compile + Validation */}
      <div
        className={cn(
          "fixed bottom-[var(--statusbar-h)] left-[var(--sidebar-w)] right-0",
          "px-6 py-3 flex items-center gap-4",
          "bg-[var(--color-surface-1)] border-t border-[var(--color-surface-3)]",
          "z-10",
        )}
        data-testid="compile-bar"
      >
        <Button onClick={handleCompile} data-testid="compile-btn">
          Compile to Strategy
        </Button>

        {/* Validation messages */}
        {validation && (
          <div className="flex items-center gap-2 flex-1">
            {validation.errors.map((err, i) => (
              <Badge key={`err-${i}`} variant="destructive" className="text-[10px]">
                {err}
              </Badge>
            ))}
            {validation.warnings.map((warn, i) => (
              <Badge key={`warn-${i}`} variant="secondary" className="text-[10px] text-[var(--color-warn)]">
                {warn}
              </Badge>
            ))}
            {validation.valid && validation.errors.length === 0 && (
              <Badge variant="secondary" className="text-[10px] text-[var(--color-profit)]">
                Valid strategy compiled
              </Badge>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export function VisualBuilder() {
  return (
    <ReactFlowProvider>
      <VisualBuilderInner />
    </ReactFlowProvider>
  );
}
