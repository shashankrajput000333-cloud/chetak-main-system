import { Treemap, ResponsiveContainer, Tooltip } from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { useRiskMetrics } from "@/hooks/queries/useRisk";
import { formatPercent } from "@/lib/formatters";
import { cn } from "@/lib/utils";

interface RiskFactorData {
  risk_decomposition?: {
    systematic?: {
      market?: number;
      style?: number;
    };
    unsystematic?: {
      stock_specific?: number;
    };
  };
  total_risk_pct?: number;
}

interface SunburstNode {
  name: string;
  size: number;
  pct: number;
  fill: string;
  children?: SunburstNode[];
}

/**
 * Build nested treemap data from risk decomposition.
 * Falls back to default proportions when API data is incomplete.
 */
function buildSunburstData(data: RiskFactorData | undefined): SunburstNode[] {
  const decomp = data?.risk_decomposition;
  const totalRisk = data?.total_risk_pct ?? 100;

  const market = decomp?.systematic?.market ?? totalRisk * 0.4;
  const style = decomp?.systematic?.style ?? totalRisk * 0.2;
  const stockSpecific = decomp?.unsystematic?.stock_specific ?? totalRisk * 0.4;

  return [
    {
      name: "Systematic",
      size: market + style,
      pct: ((market + style) / totalRisk) * 100,
      fill: "rgba(99, 102, 241, 0.3)",
      children: [
        {
          name: "Market",
          size: market,
          pct: (market / totalRisk) * 100,
          fill: "#6366f1",
        },
        {
          name: "Style",
          size: style,
          pct: (style / totalRisk) * 100,
          fill: "#818cf8",
        },
      ],
    },
    {
      name: "Unsystematic",
      size: stockSpecific,
      pct: (stockSpecific / totalRisk) * 100,
      fill: "rgba(245, 158, 11, 0.3)",
      children: [
        {
          name: "Stock-specific",
          size: stockSpecific,
          pct: (stockSpecific / totalRisk) * 100,
          fill: "#f59e0b",
        },
      ],
    },
  ];
}

/**
 * Custom content renderer for the sunburst-style treemap.
 */
function SunburstContent(props: {
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  name?: string;
  pct?: number;
  fill?: string;
}) {
  const { x = 0, y = 0, width = 0, height = 0, name, pct = 0, fill } = props;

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
        rx={3}
      />
      {width > 60 && height > 30 && (
        <>
          <text
            x={x + width / 2}
            y={y + height / 2 - 4}
            textAnchor="middle"
            fill="var(--color-text-primary)"
            fontSize={Math.min(11, width / 7)}
          >
            {name}
          </text>
          <text
            x={x + width / 2}
            y={y + height / 2 + 10}
            textAnchor="middle"
            fill="var(--color-text-secondary)"
            fontSize={Math.min(9, width / 8)}
            fontFamily="JetBrains Mono, monospace"
          >
            {formatPercent(pct)}
          </text>
        </>
      )}
    </g>
  );
}

/**
 * Custom tooltip for sunburst chart.
 */
function SunburstTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: Array<{ payload?: SunburstNode }>;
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
        {formatPercent(node.pct)} of total risk
      </p>
    </div>
  );
}

/**
 * RiskSunburst -- Risk decomposition treemap.
 *
 * Shows total risk broken into systematic (market + style) and
 * unsystematic (stock-specific) components.
 * Uses a nested Recharts Treemap as a sunburst proxy.
 * Data from useRiskMetrics() (refreshed every 5s).
 */
export function RiskSunburst() {
  const { data, isLoading, error, refetch } = useRiskMetrics();

  const metrics = data as RiskFactorData | undefined;
  const treeData = buildSunburstData(metrics);

  return (
    <div className="p-3 h-full" data-testid="risk-sunburst">
      <ChartWrapper
        isLoading={isLoading}
        error={error instanceof Error ? error : null}
        isEmpty={false}
        onRetry={() => refetch()}
        heightClass="h-full"
        testId="risk-sunburst-chart"
      >
        <ResponsiveContainer width="100%" height="100%">
          <Treemap
            data={treeData}
            dataKey="size"
            nameKey="name"
            type="nest"
            content={<SunburstContent />}
            isAnimationActive={false}
          >
            <Tooltip content={<SunburstTooltip />} />
          </Treemap>
        </ResponsiveContainer>
      </ChartWrapper>
    </div>
  );
}
