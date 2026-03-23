/**
 * Workspace presets — define which widgets appear in each workspace view.
 *
 * Each preset has a name, keyboard shortcut, and list of widget IDs
 * that should be rendered in that workspace.
 */

export interface WorkspacePreset {
  /** Display name */
  name: string;
  /** Keyboard shortcut (e.g. "Ctrl+1") */
  shortcut: string;
  /** Widget IDs to include in this workspace */
  widgets: string[];
}

export const WORKSPACE_PRESETS: Record<string, WorkspacePreset> = {
  trading: {
    name: "Trading",
    shortcut: "Ctrl+1",
    widgets: [
      "kpi-cards",
      "equity-curve",
      "positions-table",
      "orders-table",
      "strategy-health",
      "regime-panel",
      "decision-feed",
      "system-status",
    ],
  },
  analytics: {
    name: "Analytics",
    shortcut: "Ctrl+2",
    widgets: [
      "cumulative-returns",
      "drawdown",
      "qq-plot",
      "return-violin",
      "yearly-bars",
      "pnl-waterfall",
      "factor-attribution",
      "capital-sankey",
      "calendar-heatmap",
    ],
  },
  risk: {
    name: "Risk",
    shortcut: "Ctrl+3",
    widgets: [
      "var-gauge",
      "correlation-heatmap",
      "exposure-treemap",
      "daily-loss-progress",
      "otr-monitor",
      "margin-usage",
      "risk-sunburst",
      "kill-switch-panel",
      "adaptive-risk-state",
    ],
  },
  ml: {
    name: "ML Pipeline",
    shortcut: "Ctrl+4",
    widgets: [
      "model-lifecycle",
      "training-dag",
      "model-comparison",
      "drift-heatmap",
      "anomaly-distance",
      "feature-importance",
      "parameter-surface",
      "regime-hmm",
    ],
  },
  simulation: {
    name: "Simulation Lab",
    shortcut: "Ctrl+5",
    widgets: [
      "sim-backtest-config",
      "sim-equity-mc",
      "sim-multi-tf-matrix",
      "sim-regime-tearsheet",
      "sim-trade-scatter",
      "sim-cost-waterfall",
      "sim-walk-forward",
      "sim-universe-heatmap",
      "sim-top-performers",
      "sim-dsr-ranking",
      "sim-drawdown",
      "sim-monthly-calendar",
    ],
  },
  operations: {
    name: "Operations",
    shortcut: "Ctrl+6",
    widgets: [
      "pipeline-dag",
      "task-feed",
      "broker-status",
      "system-health",
    ],
  },
  custom: {
    name: "Custom",
    shortcut: "Ctrl+7",
    widgets: [], // User-configured
  },
};

/** Get workspace preset by ID */
export function getPreset(id: string): WorkspacePreset | undefined {
  return WORKSPACE_PRESETS[id];
}

/** Get all preset IDs */
export function getPresetIds(): string[] {
  return Object.keys(WORKSPACE_PRESETS);
}
