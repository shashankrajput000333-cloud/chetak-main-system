import { ChartWrapper } from "./ChartWrapper";
import { cn } from "@/lib/utils";

interface HeatmapChartProps {
  /** 2D numeric array [rows][cols] */
  data: number[][];
  /** X-axis labels */
  xLabels: string[];
  /** Y-axis labels */
  yLabels: string[];
  /** Color scale: [min-color, mid-color, max-color] */
  colorScale?: [string, string, string];
  /** Min value for color mapping */
  minValue?: number;
  /** Max value for color mapping */
  maxValue?: number;
  /** Format function for cell value */
  format?: (v: number) => string;
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
  heightClass?: string;
}

/**
 * Interpolate between two hex colors.
 */
function interpolateColor(c1: string, c2: string, t: number): string {
  const hex = (s: string) => parseInt(s, 16);
  const r1 = hex(c1.slice(1, 3)),
    g1 = hex(c1.slice(3, 5)),
    b1 = hex(c1.slice(5, 7));
  const r2 = hex(c2.slice(1, 3)),
    g2 = hex(c2.slice(3, 5)),
    b2 = hex(c2.slice(5, 7));

  const r = Math.round(r1 + (r2 - r1) * t);
  const g = Math.round(g1 + (g2 - g1) * t);
  const b = Math.round(b1 + (b2 - b1) * t);

  return `#${r.toString(16).padStart(2, "0")}${g.toString(16).padStart(2, "0")}${b.toString(16).padStart(2, "0")}`;
}

function getCellColor(
  value: number,
  min: number,
  max: number,
  colorScale: [string, string, string],
): string {
  if (max === min) return colorScale[1];
  const mid = (min + max) / 2;
  if (value <= mid) {
    const t = (value - min) / (mid - min);
    return interpolateColor(colorScale[0], colorScale[1], t);
  } else {
    const t = (value - mid) / (max - mid);
    return interpolateColor(colorScale[1], colorScale[2], t);
  }
}

/**
 * HeatmapChart — CSS-grid based heatmap for correlation matrices, monthly returns, etc.
 *
 * Uses a diverging color scale (default: red-neutral-green for P&L).
 * Pure CSS implementation — no heavy charting library overhead.
 */
export function HeatmapChart({
  data,
  xLabels,
  yLabels,
  colorScale = ["#ff1744", "#1a1a24", "#00c853"],
  minValue,
  maxValue,
  format = (v) => v.toFixed(1),
  isLoading,
  error,
  onRetry,
  heightClass = "h-64",
}: HeatmapChartProps) {
  // Compute bounds from data if not provided
  const flatData = data.flat();
  const computedMin = minValue ?? Math.min(...flatData);
  const computedMax = maxValue ?? Math.max(...flatData);

  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={data.length === 0 || flatData.length === 0}
      onRetry={onRetry}
      heightClass={heightClass}
      testId="heatmap-chart"
    >
      <div className="w-full h-full overflow-auto p-2">
        <div
          className="grid gap-px"
          style={{
            gridTemplateColumns: `auto repeat(${xLabels.length}, 1fr)`,
          }}
          role="grid"
          aria-label="Heatmap"
        >
          {/* Header row: empty corner + x-labels */}
          <div />
          {xLabels.map((label) => (
            <div
              key={`x-${label}`}
              className="text-[10px] text-center text-[var(--color-text-muted)] font-mono px-1 truncate"
            >
              {label}
            </div>
          ))}

          {/* Data rows */}
          {yLabels.map((yLabel, rowIdx) => (
            <>
              <div
                key={`y-${yLabel}`}
                className="text-[10px] text-right text-[var(--color-text-muted)] font-mono pr-2 flex items-center justify-end"
              >
                {yLabel}
              </div>
              {xLabels.map((xLabel, colIdx) => {
                const value = data[rowIdx]?.[colIdx] ?? 0;
                const bg = getCellColor(
                  value,
                  computedMin,
                  computedMax,
                  colorScale,
                );
                return (
                  <div
                    key={`${yLabel}-${xLabel}`}
                    className={cn(
                      "flex items-center justify-center rounded-sm",
                      "text-[9px] font-mono text-[var(--color-text-primary)]",
                      "min-h-6 min-w-6",
                    )}
                    style={{ backgroundColor: bg }}
                    title={`${yLabel} / ${xLabel}: ${format(value)}`}
                    role="gridcell"
                  >
                    {format(value)}
                  </div>
                );
              })}
            </>
          ))}
        </div>
      </div>
    </ChartWrapper>
  );
}
