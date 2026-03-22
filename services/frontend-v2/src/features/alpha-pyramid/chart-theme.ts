/**
 * Shared chart styling constants for Alpha Pyramid recharts components.
 * Dark terminal aesthetic with glass-morphism tooltips.
 */

import type { CSSProperties } from "react";

export const CHART_TOOLTIP_STYLE: CSSProperties = {
  backgroundColor: "rgba(17, 17, 24, 0.95)",
  border: "1px solid var(--color-border)",
  borderRadius: 8,
  backdropFilter: "blur(8px)",
  color: "var(--color-text-primary)",
  fontSize: 12,
};

export const CHART_GRID_STYLE = {
  stroke: "var(--color-border)",
  strokeOpacity: 0.5,
  strokeDasharray: "3 3",
} as const;

export const CHART_AXIS_TICK = {
  fill: "var(--color-text-muted)",
  fontSize: 11,
} as const;

export const CHART_AXIS_LINE = {
  stroke: "var(--color-border)",
} as const;

/** Ordered palette that pulls from CSS custom properties where possible. */
export const CHART_COLORS = [
  "var(--color-primary)",
  "var(--color-profit)",
  "var(--color-warn)",
  "var(--color-info)",
  "#a855f7",
  "#ec4899",
] as const;

/**
 * Layer gradient palette — transitions from muted slate (bottom/widest layer)
 * to bright indigo (top/narrowest layer).
 */
export const LAYER_GRADIENT = [
  "#3b3b5c",
  "#4a4a7a",
  "#5a5a98",
  "#6366f1",
  "#818cf8",
  "#a5b4fc",
] as const;
