import { lazy, Suspense } from "react";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { Skeleton } from "@/components/ui/skeleton";
import type { TearsheetSummary } from "./types";

const Plot = lazy(() => import("react-plotly.js"));

interface PnLWaterfallProps {
  data: TearsheetSummary | null;
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
}

/**
 * PnLWaterfall -- Plotly waterfall chart decomposing gross P&L through
 * Indian 6-component fee structure to net P&L.
 */
export function PnLWaterfall({
  data,
  isLoading,
  error,
  onRetry,
}: PnLWaterfallProps) {
  if (!data && !isLoading && !error) {
    return (
      <ChartWrapper isEmpty heightClass="h-full" testId="pnl-waterfall">
        <span />
      </ChartWrapper>
    );
  }

  const labels = [
    "Gross P&L",
    "Brokerage",
    "STT",
    "Exchange",
    "GST",
    "SEBI Fee",
    "Stamp Duty",
    "Slippage",
    "Net P&L",
  ];

  const values = data
    ? [
        data.gross_pnl,
        -Math.abs(data.brokerage),
        -Math.abs(data.stt),
        -Math.abs(data.exchange_fees),
        -Math.abs(data.gst),
        -Math.abs(data.sebi_fee),
        -Math.abs(data.stamp_duty),
        -Math.abs(data.slippage),
        data.net_pnl,
      ]
    : [];

  const measure = data
    ? [
        "absolute",
        "relative",
        "relative",
        "relative",
        "relative",
        "relative",
        "relative",
        "relative",
        "total",
      ]
    : [];

  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={!data}
      onRetry={onRetry}
      heightClass="h-full"
      testId="pnl-waterfall"
    >
      <div data-testid="pnl-waterfall-plotly" className="w-full h-full">
        <Suspense
          fallback={
            <Skeleton className="h-full w-full bg-[var(--color-surface-2)]" />
          }
        >
          <Plot
            data={[
              {
                type: "waterfall" as const,
                orientation: "v",
                x: labels,
                y: values,
                measure: measure as unknown[],
                connector: { line: { color: "#2a2a38", width: 1 } },
                increasing: { marker: { color: "#00c853" } },
                decreasing: { marker: { color: "#ff1744" } },
                totals: {
                  marker: {
                    color: (data?.net_pnl ?? 0) >= 0 ? "#00c853" : "#ff1744",
                  },
                },
                textposition: "outside",
                textfont: {
                  family: "JetBrains Mono, monospace",
                  size: 9,
                  color: "#8888a0",
                },
              // eslint-disable-next-line @typescript-eslint/no-explicit-any
              } as any,
            ]}
            layout={{
              paper_bgcolor: "transparent",
              plot_bgcolor: "transparent",
              font: { color: "#8888a0", size: 10, family: "Inter, sans-serif" },
              margin: { t: 16, r: 16, b: 60, l: 48 },
              xaxis: {
                tickangle: -45,
                tickfont: { size: 9 },
              },
              yaxis: {
                gridcolor: "#222233",
                zerolinecolor: "#2a2a38",
                tickfont: { family: "JetBrains Mono, monospace", size: 9 },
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
