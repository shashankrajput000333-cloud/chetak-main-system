import { lazy, Suspense, useMemo } from "react";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { Skeleton } from "@/components/ui/skeleton";
import type { CapitalFlowData } from "./types";

const Plot = lazy(() => import("react-plotly.js"));

interface CapitalSankeyProps {
  data: CapitalFlowData | null;
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
}

/**
 * CapitalSankey -- Plotly Sankey diagram showing capital flow:
 * Initial Capital -> Strategy allocations -> Realized P&L / Unrealized / Fees -> Net
 */
export function CapitalSankey({
  data,
  isLoading,
  error,
  onRetry,
}: CapitalSankeyProps) {
  const sankeyData = useMemo(() => {
    if (!data) return null;

    // Build nodes: [Initial Capital, ...strategies, Realized P&L, Unrealized P&L, Fees, Net Value]
    const labels = [
      "Initial Capital",
      ...data.strategy_allocations.map((s) => s.name),
      "Realized P&L",
      "Unrealized P&L",
      "Fees",
      "Net Value",
    ];

    const stratCount = data.strategy_allocations.length;
    const realizedIdx = 1 + stratCount;
    const unrealizedIdx = 2 + stratCount;
    const feesIdx = 3 + stratCount;
    const netIdx = 4 + stratCount;

    const source: number[] = [];
    const target: number[] = [];
    const value: number[] = [];
    const linkColor: string[] = [];

    // Initial capital -> each strategy
    data.strategy_allocations.forEach((s, i) => {
      source.push(0);
      target.push(1 + i);
      value.push(Math.abs(s.amount));
      linkColor.push("rgba(99, 102, 241, 0.3)");
    });

    // Each strategy -> Realized P&L, Unrealized P&L, Fees (proportional)
    const totalAlloc = data.strategy_allocations.reduce(
      (sum, s) => sum + Math.abs(s.amount),
      0,
    );

    data.strategy_allocations.forEach((s, i) => {
      const proportion = totalAlloc > 0 ? Math.abs(s.amount) / totalAlloc : 0;

      if (data.realized_pnl > 0) {
        source.push(1 + i);
        target.push(realizedIdx);
        value.push(Math.abs(data.realized_pnl * proportion));
        linkColor.push("rgba(0, 200, 83, 0.3)");
      }

      if (data.unrealized_pnl !== 0) {
        source.push(1 + i);
        target.push(unrealizedIdx);
        value.push(Math.abs(data.unrealized_pnl * proportion));
        linkColor.push("rgba(14, 165, 233, 0.3)");
      }

      if (data.total_fees > 0) {
        source.push(1 + i);
        target.push(feesIdx);
        value.push(Math.abs(data.total_fees * proportion));
        linkColor.push("rgba(255, 23, 68, 0.3)");
      }
    });

    // Realized P&L -> Net
    if (data.realized_pnl > 0) {
      source.push(realizedIdx);
      target.push(netIdx);
      value.push(Math.abs(data.realized_pnl));
      linkColor.push("rgba(0, 200, 83, 0.3)");
    }

    // Unrealized -> Net
    if (data.unrealized_pnl !== 0) {
      source.push(unrealizedIdx);
      target.push(netIdx);
      value.push(Math.abs(data.unrealized_pnl));
      linkColor.push("rgba(14, 165, 233, 0.3)");
    }

    const nodeColors = [
      "#6366f1", // Initial Capital
      ...data.strategy_allocations.map(() => "#818cf8"), // Strategies
      "#00c853", // Realized P&L
      "#0ea5e9", // Unrealized P&L
      "#ff1744", // Fees
      data.net_value >= data.initial_capital ? "#00c853" : "#ff1744", // Net Value
    ];

    return {
      labels,
      source,
      target,
      value: value.map((v) => Math.max(v, 0.01)), // Sankey requires positive values
      linkColor,
      nodeColors,
    };
  }, [data]);

  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={!data || !sankeyData}
      onRetry={onRetry}
      heightClass="h-full"
      testId="capital-sankey"
    >
      <div data-testid="capital-sankey-plotly" className="w-full h-full">
        <Suspense
          fallback={
            <Skeleton className="h-full w-full bg-[var(--color-surface-2)]" />
          }
        >
          {sankeyData && (
            <Plot
              data={[
                {
                  type: "sankey" as const,
                  orientation: "h",
                  node: {
                    pad: 15,
                    thickness: 20,
                    line: { color: "#0a0a0f", width: 0.5 },
                    label: sankeyData.labels,
                    color: sankeyData.nodeColors,
                  },
                  link: {
                    source: sankeyData.source,
                    target: sankeyData.target,
                    value: sankeyData.value,
                    color: sankeyData.linkColor,
                  },
                },
              ]}
              layout={{
                paper_bgcolor: "transparent",
                plot_bgcolor: "transparent",
                font: {
                  color: "#8888a0",
                  size: 10,
                  family: "Inter, sans-serif",
                },
                margin: { t: 8, r: 8, b: 8, l: 8 },
                autosize: true,
              }}
              config={{ displayModeBar: false, responsive: true }}
              useResizeHandler
              style={{ width: "100%", height: "100%" }}
            />
          )}
        </Suspense>
      </div>
    </ChartWrapper>
  );
}
