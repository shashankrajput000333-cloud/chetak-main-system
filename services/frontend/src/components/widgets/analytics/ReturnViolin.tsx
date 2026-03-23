import { lazy, Suspense } from "react";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { Skeleton } from "@/components/ui/skeleton";
import type { DailyReturn } from "./types";

const Plot = lazy(() => import("react-plotly.js"));

interface ReturnViolinProps {
  data: DailyReturn[];
  strategyName?: string;
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
}

/**
 * ReturnViolin -- Plotly violin plot showing daily return distribution.
 * Displays mean, median, quartiles with box overlay.
 */
export function ReturnViolin({
  data,
  strategyName = "Strategy",
  isLoading,
  error,
  onRetry,
}: ReturnViolinProps) {
  const returns = data.map((d) => d.return_pct);

  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={data.length === 0}
      onRetry={onRetry}
      heightClass="h-full"
      testId="return-violin"
    >
      <div data-testid="return-violin-plotly" className="w-full h-full">
        <Suspense
          fallback={
            <Skeleton className="h-full w-full bg-[var(--color-surface-2)]" />
          }
        >
          <Plot
            data={[
              {
                type: "violin" as const,
                y: returns,
                name: strategyName,
                box: { visible: true },
                meanline: { visible: true },
                fillcolor: "rgba(99, 102, 241, 0.3)",
                line: { color: "#6366f1", width: 1.5 },
                points: false,
              },
            ]}
            layout={{
              paper_bgcolor: "transparent",
              plot_bgcolor: "transparent",
              font: { color: "#8888a0", size: 10, family: "Inter, sans-serif" },
              margin: { t: 16, r: 16, b: 32, l: 48 },
              yaxis: {
                title: { text: "Daily Return %", font: { size: 10 } },
                gridcolor: "#222233",
                zerolinecolor: "#2a2a38",
                tickfont: { family: "JetBrains Mono, monospace", size: 9 },
              },
              xaxis: {
                showticklabels: false,
              },
              showlegend: false,
              autosize: true,
            }}
            config={{ displayModeBar: false, responsive: true }}
            useResizeHandler
            style={{ width: "100%", height: "100%" }}
          />
        </Suspense>
      </div>
    </ChartWrapper>
  );
}
