import { Treemap, ResponsiveContainer, Tooltip } from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { useRiskMetrics } from "@/hooks/queries/useRisk";
import { formatINR, formatPnL } from "@/lib/formatters";
import { cn } from "@/lib/utils";

interface ExposureItem {
  strategy?: string;
  symbol?: string;
  value?: number;
  pnl?: number;
}

interface ExposureData {
  exposure?: ExposureItem[];
}

interface TreemapNodeData {
  name: string;
  size: number;
  pnl: number;
  fill: string;
  children?: TreemapNodeData[];
}

/**
 * Custom content renderer for Treemap cells.
 * Displays symbol name and value, colored by P&L.
 */
function CustomTreemapContent(props: {
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  name?: string;
  pnl?: number;
  fill?: string;
}) {
  const { x = 0, y = 0, width = 0, height = 0, name, pnl = 0, fill } = props;

  if (width < 30 || height < 20) return null;

  return (
    <g>
      <rect
        x={x}
        y={y}
        width={width}
        height={height}
        fill={fill}
        stroke="var(--color-surface-1)"
        strokeWidth={2}
        rx={2}
      />
      {width > 50 && height > 30 && (
        <>
          <text
            x={x + width / 2}
            y={y + height / 2 - 4}
            textAnchor="middle"
            fill="var(--color-text-primary)"
            fontSize={Math.min(11, width / 6)}
            fontFamily="JetBrains Mono, monospace"
          >
            {name}
          </text>
          <text
            x={x + width / 2}
            y={y + height / 2 + 10}
            textAnchor="middle"
            fill={pnl >= 0 ? "var(--color-profit)" : "var(--color-loss)"}
            fontSize={Math.min(9, width / 8)}
            fontFamily="JetBrains Mono, monospace"
          >
            {formatPnL(pnl)}
          </text>
        </>
      )}
    </g>
  );
}

/**
 * Custom tooltip for treemap hover.
 */
function TreemapTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: Array<{ payload?: TreemapNodeData }>;
}) {
  if (!active || !payload?.length) return null;
  const node = payload[0]?.payload;
  if (!node) return null;

  return (
    <div
      className={cn(
        "bg-[var(--color-surface-2)] border border-[var(--color-surface-3)]",
        "rounded-md px-3 py-2 shadow-lg",
      )}
    >
      <p className="text-xs text-[var(--color-text-secondary)]">{node.name}</p>
      <p className="font-mono text-sm text-[var(--color-text-primary)]">
        {formatINR(node.size)}
      </p>
      <p
        className={cn(
          "font-mono text-xs",
          node.pnl >= 0
            ? "text-[var(--color-profit)]"
            : "text-[var(--color-loss)]",
        )}
      >
        P&L: {formatPnL(node.pnl)}
      </p>
    </div>
  );
}

/**
 * Build treemap data from flat exposure items.
 * Groups by strategy, then by symbol within each strategy.
 */
function buildTreemapData(items: ExposureItem[]): TreemapNodeData[] {
  const byStrategy = new Map<string, ExposureItem[]>();

  for (const item of items) {
    const key = item.strategy ?? "Unknown";
    if (!byStrategy.has(key)) byStrategy.set(key, []);
    byStrategy.get(key)!.push(item);
  }

  return [...byStrategy.entries()].map(([strategy, entries]) => ({
    name: strategy,
    size: entries.reduce((sum, e) => sum + Math.abs(e.value ?? 0), 0),
    pnl: entries.reduce((sum, e) => sum + (e.pnl ?? 0), 0),
    fill: "var(--color-surface-3)",
    children: entries.map((e) => {
      const pnl = e.pnl ?? 0;
      return {
        name: e.symbol ?? "Unknown",
        size: Math.abs(e.value ?? 0),
        pnl,
        fill:
          pnl >= 0
            ? "rgba(0, 200, 83, 0.25)"
            : "rgba(255, 23, 68, 0.25)",
      };
    }),
  }));
}

/**
 * ExposureTreemap -- Portfolio exposure visualization.
 *
 * Hierarchy: strategy -> symbol. Size = position value. Color = P&L direction.
 * Data from useRiskMetrics() (refreshed every 5s).
 */
export function ExposureTreemap() {
  const { data, isLoading, error, refetch } = useRiskMetrics();

  const metrics = data as ExposureData | undefined;
  const items = metrics?.exposure ?? [];
  const treeData = buildTreemapData(items);

  return (
    <div className="p-3 h-full" data-testid="exposure-treemap">
      <ChartWrapper
        isLoading={isLoading}
        error={error instanceof Error ? error : null}
        isEmpty={treeData.length === 0}
        onRetry={() => refetch()}
        heightClass="h-full"
        testId="exposure-treemap-chart"
      >
        <ResponsiveContainer width="100%" height="100%">
          <Treemap
            data={treeData}
            dataKey="size"
            nameKey="name"
            type="nest"
            content={<CustomTreemapContent />}
            isAnimationActive={false}
          >
            <Tooltip content={<TreemapTooltip />} />
          </Treemap>
        </ResponsiveContainer>
      </ChartWrapper>
    </div>
  );
}
