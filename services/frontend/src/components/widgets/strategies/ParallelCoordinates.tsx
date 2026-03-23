import { useMemo } from "react";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { cn } from "@/lib/utils";
import type { StrategyData } from "./types";

interface ParallelCoordinatesProps {
  strategies?: StrategyData[];
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
}

const AXES = [
  { key: "sharpe_ratio", label: "Sharpe", min: -1, max: 3 },
  { key: "sortino_ratio", label: "Sortino", min: -1, max: 4 },
  { key: "win_rate", label: "Win Rate %", min: 0, max: 100 },
  { key: "profit_factor", label: "Profit Factor", min: 0, max: 3 },
  { key: "max_drawdown", label: "Max DD %", min: 0, max: 50 },
  { key: "total_trades", label: "Trades", min: 0, max: 200 },
] as const;

type AxisKey = (typeof AXES)[number]["key"];

/**
 * Map a raw value to a normalized 0-1 position on the axis.
 */
function normalize(value: number | undefined, min: number, max: number): number {
  if (value == null) return 0;
  const clamped = Math.max(min, Math.min(max, value));
  return max === min ? 0.5 : (clamped - min) / (max - min);
}

/**
 * Get a color from the Viridis-like scale based on Sharpe ratio (first axis).
 */
function getLineColor(sharpe: number | undefined): string {
  const t = normalize(sharpe, -1, 3);
  // Interpolate from red (#ff1744) through yellow (#f59e0b) to green (#00c853)
  if (t < 0.5) {
    const r = 255;
    const g = Math.round(23 + (158 - 23) * (t * 2));
    const b = Math.round(68 + (11 - 68) * (t * 2));
    return `rgb(${r},${g},${b})`;
  }
  const r = Math.round(245 + (0 - 245) * ((t - 0.5) * 2));
  const g = Math.round(158 + (200 - 158) * ((t - 0.5) * 2));
  const b = Math.round(11 + (83 - 11) * ((t - 0.5) * 2));
  return `rgb(${r},${g},${b})`;
}

const SVG_PADDING = { top: 30, bottom: 30, left: 15, right: 15 };
const SVG_WIDTH = 600;
const SVG_HEIGHT = 280;

/**
 * ParallelCoordinates -- Custom SVG parallel coordinates chart.
 *
 * Each vertical axis represents a metric. Each polyline is one strategy,
 * colored by Sharpe ratio. Shows all 28 strategies across 6 metrics.
 */
export function ParallelCoordinates({
  strategies = [],
  isLoading,
  error,
  onRetry,
}: ParallelCoordinatesProps) {
  const plotWidth = SVG_WIDTH - SVG_PADDING.left - SVG_PADDING.right;
  const plotHeight = SVG_HEIGHT - SVG_PADDING.top - SVG_PADDING.bottom;

  const lines = useMemo(() => {
    return strategies.map((s) => {
      const points = AXES.map((axis, idx) => {
        const x = SVG_PADDING.left + (plotWidth / (AXES.length - 1)) * idx;
        const raw = s[axis.key as AxisKey];
        const normY = normalize(
          typeof raw === "number" ? raw : undefined,
          axis.min,
          axis.max,
        );
        // Invert Y so higher values are at top
        const y = SVG_PADDING.top + plotHeight * (1 - normY);
        return { x, y };
      });
      const pathD = points
        .map((p, i) => `${i === 0 ? "M" : "L"} ${p.x} ${p.y}`)
        .join(" ");
      return {
        id: s.id,
        name: s.name ?? s.type ?? s.id,
        color: getLineColor(s.sharpe_ratio),
        pathD,
      };
    });
  }, [strategies, plotWidth, plotHeight]);

  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={strategies.length === 0}
      onRetry={onRetry}
      heightClass="h-72"
      testId="parallel-coordinates"
    >
      <div className="w-full h-full overflow-x-auto">
        <svg
          viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
          className={cn("w-full h-full min-w-[400px]")}
          role="img"
          aria-label="Parallel coordinates chart comparing strategies"
        >
          {/* Axis lines */}
          {AXES.map((axis, idx) => {
            const x = SVG_PADDING.left + (plotWidth / (AXES.length - 1)) * idx;
            return (
              <g key={axis.key}>
                <line
                  x1={x}
                  y1={SVG_PADDING.top}
                  x2={x}
                  y2={SVG_PADDING.top + plotHeight}
                  stroke="var(--color-surface-3)"
                  strokeWidth={1}
                />
                <text
                  x={x}
                  y={SVG_PADDING.top - 10}
                  textAnchor="middle"
                  fill="var(--color-text-secondary)"
                  fontSize={10}
                >
                  {axis.label}
                </text>
                {/* Min/max labels */}
                <text
                  x={x}
                  y={SVG_PADDING.top + plotHeight + 15}
                  textAnchor="middle"
                  fill="var(--color-text-muted)"
                  fontSize={8}
                  className="font-mono"
                >
                  {axis.min}
                </text>
                <text
                  x={x}
                  y={SVG_PADDING.top - 2}
                  textAnchor="middle"
                  fill="var(--color-text-muted)"
                  fontSize={8}
                  className="font-mono"
                >
                  {axis.max}
                </text>
              </g>
            );
          })}

          {/* Strategy polylines */}
          {lines.map((line) => (
            <path
              key={line.id}
              d={line.pathD}
              fill="none"
              stroke={line.color}
              strokeWidth={1.5}
              strokeOpacity={0.6}
              className="hover:stroke-opacity-100 hover:stroke-[2.5px] transition-all duration-150"
            >
              <title>{line.name}</title>
            </path>
          ))}
        </svg>
      </div>
    </ChartWrapper>
  );
}
