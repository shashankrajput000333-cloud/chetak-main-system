import { useMemo, useState, useEffect, type ComponentType } from "react";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { useHyperoptResults } from "@/hooks/queries/useMLPipeline";

interface PlotProps {
  data: Array<Record<string, unknown>>;
  layout: Record<string, unknown>;
  config?: Record<string, unknown>;
  style?: React.CSSProperties;
  useResizeHandler?: boolean;
}

interface HyperoptTrial {
  param1?: number;
  param2?: number;
  sharpe?: number;
  [key: string]: unknown;
}

/**
 * ParameterSurface — 3D Plotly surface showing hyperparameter landscape.
 *
 * x = param1, y = param2, z = Sharpe ratio.
 * Colorscale: RdYlGn (red-yellow-green for bad-to-good Sharpe).
 * Data from useHyperoptResults() -> /autonomous/training-status.
 */
export function ParameterSurface() {
  const { data, isLoading, error, refetch } = useHyperoptResults();
  const [PlotComponent, setPlotComponent] = useState<ComponentType<PlotProps> | null>(null);
  const [plotLoaded, setPlotLoaded] = useState(false);

  // Dynamically import plotly on mount (ESM-compatible)
  useEffect(() => {
    let cancelled = false;
    import("react-plotly.js")
      .then((mod) => {
        if (!cancelled) {
          setPlotComponent(() => mod.default as unknown as ComponentType<PlotProps>);
          setPlotLoaded(true);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setPlotLoaded(true); // Mark as loaded even on failure
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Extract hyperopt trials from training status
  const trials: HyperoptTrial[] = useMemo(() => {
    if (!data) return [];
    if (Array.isArray(data?.trials)) return data.trials;
    if (Array.isArray(data?.hyperopt_results)) return data.hyperopt_results;
    if (data?.best_params) {
      return [data.best_params];
    }
    return [];
  }, [data]);

  // Build surface data from trials
  const surfaceData = useMemo(() => {
    if (trials.length === 0) return null;

    const param1Values = [...new Set(trials.map((t) => t.param1 ?? 0))].sort(
      (a, b) => a - b,
    );
    const param2Values = [...new Set(trials.map((t) => t.param2 ?? 0))].sort(
      (a, b) => a - b,
    );

    if (param1Values.length < 2 || param2Values.length < 2) {
      return {
        type: "scatter3d" as const,
        x: trials.map((t) => t.param1 ?? 0),
        y: trials.map((t) => t.param2 ?? 0),
        z: trials.map((t) => t.sharpe ?? 0),
      };
    }

    const zGrid: number[][] = param2Values.map((p2) =>
      param1Values.map((p1) => {
        const match = trials.find((t) => t.param1 === p1 && t.param2 === p2);
        return match?.sharpe ?? 0;
      }),
    );

    return {
      type: "surface" as const,
      x: param1Values,
      y: param2Values,
      z: zGrid,
    };
  }, [trials]);

  const Plot = PlotComponent;

  return (
    <div className="p-4 h-full flex flex-col" data-testid="parameter-surface">
      <ChartWrapper
        isLoading={isLoading}
        error={error instanceof Error ? error : null}
        isEmpty={!surfaceData && !isLoading}
        onRetry={() => refetch()}
        heightClass="h-full min-h-[200px]"
        testId="parameter-surface-chart"
      >
        {Plot && surfaceData ? (
          <div data-testid="plotly-container" className="w-full h-full">
            <Plot
              data={[
                surfaceData.type === "surface"
                  ? {
                      type: "surface",
                      x: surfaceData.x,
                      y: surfaceData.y,
                      z: surfaceData.z,
                      colorscale: "RdYlGn",
                      showscale: true,
                      colorbar: {
                        title: "Sharpe",
                        titleside: "right",
                        titlefont: { size: 10, color: "#8888a0" },
                        tickfont: { size: 9, color: "#8888a0" },
                      },
                    }
                  : {
                      type: "scatter3d",
                      mode: "markers",
                      x: surfaceData.x,
                      y: surfaceData.y,
                      z: surfaceData.z,
                      marker: {
                        size: 4,
                        color: surfaceData.z,
                        colorscale: "RdYlGn",
                        showscale: true,
                      },
                    },
              ]}
              layout={{
                autosize: true,
                paper_bgcolor: "rgba(0,0,0,0)",
                plot_bgcolor: "rgba(0,0,0,0)",
                margin: { l: 0, r: 0, t: 20, b: 0 },
                scene: {
                  xaxis: {
                    title: "Param 1",
                    titlefont: { size: 10, color: "#8888a0" },
                    tickfont: { size: 9, color: "#55556a" },
                    gridcolor: "#222233",
                    zerolinecolor: "#222233",
                  },
                  yaxis: {
                    title: "Param 2",
                    titlefont: { size: 10, color: "#8888a0" },
                    tickfont: { size: 9, color: "#55556a" },
                    gridcolor: "#222233",
                    zerolinecolor: "#222233",
                  },
                  zaxis: {
                    title: "Sharpe",
                    titlefont: { size: 10, color: "#8888a0" },
                    tickfont: { size: 9, color: "#55556a" },
                    gridcolor: "#222233",
                    zerolinecolor: "#222233",
                  },
                  camera: {
                    eye: { x: 1.5, y: 1.5, z: 0.8 },
                  },
                  bgcolor: "rgba(0,0,0,0)",
                },
                font: { color: "#8888a0" },
              }}
              config={{
                displayModeBar: false,
                responsive: true,
              }}
              useResizeHandler
              style={{ width: "100%", height: "100%" }}
            />
          </div>
        ) : plotLoaded && !Plot && !isLoading ? (
          <div
            className="flex items-center justify-center h-full text-[var(--color-text-muted)] text-sm"
            data-testid="plotly-unavailable"
          >
            3D visualization requires plotly.js
          </div>
        ) : null}
      </ChartWrapper>
    </div>
  );
}
