import { type ComponentType, type LazyExoticComponent } from "react";

export type WidgetCategory =
  | "trading"
  | "analytics"
  | "risk"
  | "ml"
  | "operations"
  | "system";

export interface WidgetRegistration {
  /** Unique widget identifier (used in layouts) */
  id: string;
  /** Display title shown in widget header */
  title: string;
  /** Category for filtering and grouping */
  category: WidgetCategory;
  /** Lazy-loaded component */
  component: LazyExoticComponent<ComponentType>;
  /** Default grid size in react-grid-layout units */
  defaultSize: { w: number; h: number };
  /** Minimum grid size */
  minSize?: { w: number; h: number };
  /** Description for widget picker */
  description?: string;
}

const WIDGET_REGISTRY = new Map<string, WidgetRegistration>();

/** Register a widget in the global registry */
export function registerWidget(reg: WidgetRegistration): void {
  WIDGET_REGISTRY.set(reg.id, reg);
}

/** Get a widget registration by ID */
export function getWidget(id: string): WidgetRegistration | undefined {
  return WIDGET_REGISTRY.get(id);
}

/** Get all widgets for a given category */
export function getWidgetsByCategory(
  category: WidgetCategory,
): WidgetRegistration[] {
  return [...WIDGET_REGISTRY.values()].filter(
    (w) => w.category === category,
  );
}

/** Get all registered widget IDs */
export function getAllWidgetIds(): string[] {
  return [...WIDGET_REGISTRY.keys()];
}

/** Get all registered widgets */
export function getAllWidgets(): WidgetRegistration[] {
  return [...WIDGET_REGISTRY.values()];
}

/** Check if a widget ID is registered */
export function isWidgetRegistered(id: string): boolean {
  return WIDGET_REGISTRY.has(id);
}

// ----------------------------------------------------------------
// Widget Registrations — lazy imports for code-splitting
// ----------------------------------------------------------------
// NOTE: Widget components will be built in WP-2/WP-3.
// Registrations here use placeholder stubs until real widgets are created.
// The registry pattern ensures widgets are discoverable + lazy-loadable.

import { lazy } from "react";

// -- Placeholder component for widgets not yet implemented --
const WidgetPlaceholder = lazy(() =>
  import("./WidgetPlaceholder").then((m) => ({ default: m.WidgetPlaceholder })),
);

// -- WP-2 Dashboard widgets (real implementations) --
const KPICards = lazy(() =>
  import("@/components/widgets/dashboard/KPICards").then((m) => ({ default: m.KPICards })),
);
const EquityCurveWidget = lazy(() =>
  import("@/components/widgets/dashboard/EquityCurveWidget").then((m) => ({
    default: m.EquityCurveWidget,
  })),
);
const PositionsTable = lazy(() =>
  import("@/components/widgets/dashboard/PositionsTable").then((m) => ({
    default: m.PositionsTable,
  })),
);
const OrdersTable = lazy(() =>
  import("@/components/widgets/dashboard/OrdersTable").then((m) => ({
    default: m.OrdersTable,
  })),
);
const StrategyHealth = lazy(() =>
  import("@/components/widgets/dashboard/StrategyHealth").then((m) => ({
    default: m.StrategyHealth,
  })),
);
const RegimePanel = lazy(() =>
  import("@/components/widgets/dashboard/RegimePanel").then((m) => ({
    default: m.RegimePanel,
  })),
);
const DecisionFeed = lazy(() =>
  import("@/components/widgets/dashboard/DecisionFeed").then((m) => ({
    default: m.DecisionFeed,
  })),
);
const SystemStatusWidget = lazy(() =>
  import("@/components/widgets/dashboard/SystemStatus").then((m) => ({
    default: m.SystemStatus,
  })),
);

// Trading widgets
registerWidget({
  id: "kpi-cards",
  title: "KPI Summary",
  category: "trading",
  component: KPICards,
  defaultSize: { w: 12, h: 2 },
  minSize: { w: 6, h: 2 },
  description: "Key performance indicators — P&L, win rate, positions, orders",
});

registerWidget({
  id: "equity-curve",
  title: "Equity Curve",
  category: "trading",
  component: EquityCurveWidget,
  defaultSize: { w: 8, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Cumulative equity curve with benchmark overlay",
});

registerWidget({
  id: "positions-table",
  title: "Open Positions",
  category: "trading",
  component: PositionsTable,
  defaultSize: { w: 6, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Live positions with unrealized P&L",
});

registerWidget({
  id: "orders-table",
  title: "Recent Orders",
  category: "trading",
  component: OrdersTable,
  defaultSize: { w: 6, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Order feed with status, fills, and decision context",
});

registerWidget({
  id: "strategy-health",
  title: "Strategy Health",
  category: "trading",
  component: StrategyHealth,
  defaultSize: { w: 4, h: 4 },
  minSize: { w: 3, h: 3 },
  description: "Strategy status grid with health indicators",
});

registerWidget({
  id: "regime-panel",
  title: "Regime Panel",
  category: "trading",
  component: RegimePanel,
  defaultSize: { w: 4, h: 3 },
  minSize: { w: 3, h: 2 },
  description: "Current market regime with HMM state probabilities",
});

registerWidget({
  id: "decision-feed",
  title: "Decision Feed",
  category: "trading",
  component: DecisionFeed,
  defaultSize: { w: 4, h: 4 },
  minSize: { w: 3, h: 3 },
  description: "Real-time autonomous decision stream with reasoning",
});

registerWidget({
  id: "system-status",
  title: "System Status",
  category: "system",
  component: SystemStatusWidget,
  defaultSize: { w: 12, h: 2 },
  minSize: { w: 6, h: 2 },
  description: "Service health, connections, latencies",
});

// -- WP-3 Strategy widgets (real implementations) --
const MonthlyHeatmapLazy = lazy(() =>
  import("@/components/widgets/strategies/MonthlyHeatmap").then((m) => ({
    default: m.MonthlyHeatmap,
  })),
);
const RollingSharpeLazy = lazy(() =>
  import("@/components/widgets/strategies/RollingSharpe").then((m) => ({
    default: m.RollingSharpe,
  })),
);
const StrategyRadarLazy = lazy(() =>
  import("@/components/widgets/strategies/StrategyRadar").then((m) => ({
    default: m.StrategyRadar,
  })),
);
const StrategyFunnelLazy = lazy(() =>
  import("@/components/widgets/strategies/StrategyFunnel").then((m) => ({
    default: m.StrategyFunnel,
  })),
);
const ParallelCoordinatesLazy = lazy(() =>
  import("@/components/widgets/strategies/ParallelCoordinates").then((m) => ({
    default: m.ParallelCoordinates,
  })),
);

// -- WP-5 Analytics tearsheet widgets (real implementations) --
const CumulativeReturnsWidgetLazy = lazy(() =>
  import("@/components/widgets/analytics/CumulativeReturnsWidget").then((m) => ({
    default: m.CumulativeReturnsWidget,
  })),
);
const AnalyticsDrawdownWidgetLazy = lazy(() =>
  import("@/components/widgets/analytics/DrawdownWidget").then((m) => ({
    default: m.DrawdownWidget,
  })),
);
const QQPlotWidgetLazy = lazy(() =>
  import("@/components/widgets/analytics/QQPlotWidget").then((m) => ({
    default: m.QQPlotWidget,
  })),
);
const ReturnViolinWidgetLazy = lazy(() =>
  import("@/components/widgets/analytics/ReturnViolinWidget").then((m) => ({
    default: m.ReturnViolinWidget,
  })),
);
const YearlyReturnsWidgetLazy = lazy(() =>
  import("@/components/widgets/analytics/YearlyReturnsWidget").then((m) => ({
    default: m.YearlyReturnsWidget,
  })),
);
const PnLWaterfallWidgetLazy = lazy(() =>
  import("@/components/widgets/analytics/PnLWaterfallWidget").then((m) => ({
    default: m.PnLWaterfallWidget,
  })),
);
const FactorAttributionWidgetLazy = lazy(() =>
  import("@/components/widgets/analytics/FactorAttributionWidget").then((m) => ({
    default: m.FactorAttributionWidget,
  })),
);
const CapitalSankeyWidgetLazy = lazy(() =>
  import("@/components/widgets/analytics/CapitalSankeyWidget").then((m) => ({
    default: m.CapitalSankeyWidget,
  })),
);
const CalendarHeatmapWidgetLazy = lazy(() =>
  import("@/components/widgets/analytics/CalendarHeatmapWidget").then((m) => ({
    default: m.CalendarHeatmapWidget,
  })),
);

// Analytics widgets — WP-5 tearsheet (9 widgets)
registerWidget({
  id: "cumulative-returns",
  title: "Cumulative Returns",
  category: "analytics",
  component: CumulativeReturnsWidgetLazy,
  defaultSize: { w: 4, h: 4 },
  minSize: { w: 3, h: 3 },
  description: "Strategy vs Nifty 50 benchmark, rebased to 100",
});

registerWidget({
  id: "drawdown",
  title: "Drawdown Chart",
  category: "analytics",
  component: AnalyticsDrawdownWidgetLazy,
  defaultSize: { w: 4, h: 4 },
  minSize: { w: 3, h: 3 },
  description: "Peak-to-trough drawdown over time",
});

registerWidget({
  id: "qq-plot",
  title: "Q-Q Plot",
  category: "analytics",
  component: QQPlotWidgetLazy,
  defaultSize: { w: 4, h: 4 },
  minSize: { w: 3, h: 3 },
  description: "Observed vs theoretical quantiles with kurtosis annotation",
});

registerWidget({
  id: "return-violin",
  title: "Return Distribution",
  category: "analytics",
  component: ReturnViolinWidgetLazy,
  defaultSize: { w: 4, h: 4 },
  minSize: { w: 3, h: 3 },
  description: "Violin plot of daily return distribution",
});

registerWidget({
  id: "yearly-bars",
  title: "Yearly Returns",
  category: "analytics",
  component: YearlyReturnsWidgetLazy,
  defaultSize: { w: 4, h: 4 },
  minSize: { w: 3, h: 3 },
  description: "Annual return bars (green/red)",
});

registerWidget({
  id: "pnl-waterfall",
  title: "P&L Waterfall",
  category: "analytics",
  component: PnLWaterfallWidgetLazy,
  defaultSize: { w: 4, h: 4 },
  minSize: { w: 3, h: 3 },
  description: "Fee decomposition: gross to net P&L",
});

registerWidget({
  id: "factor-attribution",
  title: "Factor Attribution",
  category: "analytics",
  component: FactorAttributionWidgetLazy,
  defaultSize: { w: 4, h: 4 },
  minSize: { w: 3, h: 3 },
  description: "Brinson-Fachler allocation/selection/interaction effects",
});

registerWidget({
  id: "capital-sankey",
  title: "Capital Flow",
  category: "analytics",
  component: CapitalSankeyWidgetLazy,
  defaultSize: { w: 4, h: 4 },
  minSize: { w: 3, h: 3 },
  description: "Capital flow from initial to strategies to P&L",
});

registerWidget({
  id: "calendar-heatmap",
  title: "Calendar Heatmap",
  category: "analytics",
  component: CalendarHeatmapWidgetLazy,
  defaultSize: { w: 4, h: 4 },
  minSize: { w: 3, h: 3 },
  description: "GitHub-style daily return calendar",
});

// Analytics widgets — WP-3 legacy (kept for strategy preset)
registerWidget({
  id: "monthly-heatmap",
  title: "Monthly Returns Heatmap",
  category: "analytics",
  component: MonthlyHeatmapLazy,
  defaultSize: { w: 6, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Monthly return percentages as color-coded grid",
});

registerWidget({
  id: "rolling-sharpe",
  title: "Rolling Sharpe Ratio",
  category: "analytics",
  component: RollingSharpeLazy,
  defaultSize: { w: 6, h: 3 },
  minSize: { w: 4, h: 2 },
  description: "Rolling 20-day Sharpe vs benchmark",
});

registerWidget({
  id: "return-distribution",
  title: "Return Distribution (Legacy)",
  category: "analytics",
  component: ReturnViolinWidgetLazy,
  defaultSize: { w: 6, h: 3 },
  minSize: { w: 4, h: 2 },
  description: "Daily return distribution violin plot",
});

// Strategy comparison widgets
registerWidget({
  id: "strategy-radar",
  title: "Strategy Radar",
  category: "analytics",
  component: StrategyRadarLazy,
  defaultSize: { w: 6, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Multi-metric radar comparison of selected strategies",
});

registerWidget({
  id: "strategy-funnel",
  title: "Signal Funnel",
  category: "analytics",
  component: StrategyFunnelLazy,
  defaultSize: { w: 6, h: 3 },
  minSize: { w: 4, h: 2 },
  description: "Signal-to-execution pipeline conversion funnel",
});

registerWidget({
  id: "parallel-coordinates",
  title: "Parallel Coordinates",
  category: "analytics",
  component: ParallelCoordinatesLazy,
  defaultSize: { w: 12, h: 3 },
  minSize: { w: 6, h: 2 },
  description: "Multi-dimensional strategy comparison across metrics",
});

// -- WP-4 Risk widgets (real implementations) --
const VaRGauge = lazy(() =>
  import("@/components/widgets/risk/VaRGauge").then((m) => ({
    default: m.VaRGauge,
  })),
);
const CorrelationHeatmapWidget = lazy(() =>
  import("@/components/widgets/risk/CorrelationHeatmap").then((m) => ({
    default: m.CorrelationHeatmap,
  })),
);
const ExposureTreemapWidget = lazy(() =>
  import("@/components/widgets/risk/ExposureTreemap").then((m) => ({
    default: m.ExposureTreemap,
  })),
);
const DailyLossProgressWidget = lazy(() =>
  import("@/components/widgets/risk/DailyLossProgress").then((m) => ({
    default: m.DailyLossProgress,
  })),
);
const OTRMonitorWidget = lazy(() =>
  import("@/components/widgets/risk/OTRMonitor").then((m) => ({
    default: m.OTRMonitor,
  })),
);
const MarginUsageWidget = lazy(() =>
  import("@/components/widgets/risk/MarginUsage").then((m) => ({
    default: m.MarginUsage,
  })),
);
const RiskSunburstWidget = lazy(() =>
  import("@/components/widgets/risk/RiskSunburst").then((m) => ({
    default: m.RiskSunburst,
  })),
);
const KillSwitchPanelWidget = lazy(() =>
  import("@/components/widgets/risk/KillSwitchPanel").then((m) => ({
    default: m.KillSwitchPanel,
  })),
);
const AdaptiveRiskStateWidget = lazy(() =>
  import("@/components/widgets/risk/AdaptiveRiskState").then((m) => ({
    default: m.AdaptiveRiskState,
  })),
);

// Risk widgets
registerWidget({
  id: "var-gauge",
  title: "Value-at-Risk",
  category: "risk",
  component: VaRGauge,
  defaultSize: { w: 4, h: 3 },
  minSize: { w: 3, h: 2 },
  description: "Daily VaR gauge with 95% confidence interval",
});

registerWidget({
  id: "correlation-heatmap",
  title: "Correlation Heatmap",
  category: "risk",
  component: CorrelationHeatmapWidget,
  defaultSize: { w: 6, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Symbol-by-symbol correlation matrix",
});

registerWidget({
  id: "exposure-treemap",
  title: "Exposure Treemap",
  category: "risk",
  component: ExposureTreemapWidget,
  defaultSize: { w: 6, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Portfolio exposure by strategy and symbol",
});

registerWidget({
  id: "daily-loss-progress",
  title: "Daily Loss Limit",
  category: "risk",
  component: DailyLossProgressWidget,
  defaultSize: { w: 4, h: 2 },
  minSize: { w: 3, h: 2 },
  description: "Daily loss consumption vs configured limit",
});

registerWidget({
  id: "otr-monitor",
  title: "OTR Monitor",
  category: "risk",
  component: OTRMonitorWidget,
  defaultSize: { w: 4, h: 3 },
  minSize: { w: 3, h: 2 },
  description: "Order-to-Trade ratio vs SEBI limit (50)",
});

registerWidget({
  id: "margin-usage",
  title: "Margin Usage",
  category: "risk",
  component: MarginUsageWidget,
  defaultSize: { w: 4, h: 3 },
  minSize: { w: 3, h: 2 },
  description: "Margin utilization by segment and product type",
});

registerWidget({
  id: "risk-sunburst",
  title: "Risk Decomposition",
  category: "risk",
  component: RiskSunburstWidget,
  defaultSize: { w: 6, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Systematic vs unsystematic risk breakdown",
});

registerWidget({
  id: "kill-switch-panel",
  title: "Kill Switch",
  category: "risk",
  component: KillSwitchPanelWidget,
  defaultSize: { w: 4, h: 4 },
  minSize: { w: 3, h: 3 },
  description: "Emergency kill switch status and history",
});

registerWidget({
  id: "adaptive-risk-state",
  title: "Adaptive Risk State",
  category: "risk",
  component: AdaptiveRiskStateWidget,
  defaultSize: { w: 4, h: 4 },
  minSize: { w: 3, h: 3 },
  description: "4-state adaptive risk manager visualization",
});

// -- WP-6 ML Pipeline widgets (real implementations) --
const ModelComparisonWidget = lazy(() =>
  import("@/components/widgets/ml/ModelComparison").then((m) => ({
    default: m.ModelComparison,
  })),
);
const DriftHeatmapWidget = lazy(() =>
  import("@/components/widgets/ml/DriftHeatmap").then((m) => ({
    default: m.DriftHeatmap,
  })),
);
const AnomalyDistanceWidget = lazy(() =>
  import("@/components/widgets/ml/AnomalyDistance").then((m) => ({
    default: m.AnomalyDistance,
  })),
);
const FeatureImportanceWidget = lazy(() =>
  import("@/components/widgets/ml/FeatureImportance").then((m) => ({
    default: m.FeatureImportance,
  })),
);
const ParameterSurfaceWidget = lazy(() =>
  import("@/components/widgets/ml/ParameterSurface").then((m) => ({
    default: m.ParameterSurface,
  })),
);
const RegimeHMMWidget = lazy(() =>
  import("@/components/widgets/ml/RegimeHMM").then((m) => ({
    default: m.RegimeHMM,
  })),
);
const ModelLifecycleWidget = lazy(() =>
  import("@/components/widgets/ml/ModelLifecycle").then((m) => ({
    default: m.ModelLifecycle,
  })),
);
const TrainingDAGWidget = lazy(() =>
  import("@/components/widgets/ml/TrainingDAG").then((m) => ({
    default: m.TrainingDAG,
  })),
);

// ML widgets
registerWidget({
  id: "model-comparison",
  title: "Model Comparison",
  category: "ml",
  component: ModelComparisonWidget,
  defaultSize: { w: 8, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Multi-model PnL comparison with Sharpe annotation",
});

registerWidget({
  id: "drift-heatmap",
  title: "Feature Drift",
  category: "ml",
  component: DriftHeatmapWidget,
  defaultSize: { w: 6, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "PSI-based feature drift heatmap",
});

registerWidget({
  id: "anomaly-distance",
  title: "Anomaly Distance",
  category: "ml",
  component: AnomalyDistanceWidget,
  defaultSize: { w: 6, h: 3 },
  minSize: { w: 4, h: 2 },
  description: "Per-symbol Mahalanobis distance with threshold",
});

registerWidget({
  id: "feature-importance",
  title: "Feature Importance",
  category: "ml",
  component: FeatureImportanceWidget,
  defaultSize: { w: 6, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Top 15 features ranked by SHAP importance",
});

registerWidget({
  id: "parameter-surface",
  title: "Parameter Surface",
  category: "ml",
  component: ParameterSurfaceWidget,
  defaultSize: { w: 6, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "3D hyperparameter landscape (Sharpe surface)",
});

registerWidget({
  id: "regime-hmm",
  title: "HMM Regime States",
  category: "ml",
  component: RegimeHMMWidget,
  defaultSize: { w: 6, h: 3 },
  minSize: { w: 4, h: 2 },
  description: "Stacked area of HMM regime state probabilities",
});

registerWidget({
  id: "model-lifecycle",
  title: "Model Lifecycle",
  category: "ml",
  component: ModelLifecycleWidget,
  defaultSize: { w: 6, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Champion/challenger/archived model status grid",
});

registerWidget({
  id: "training-dag",
  title: "Training Pipeline",
  category: "ml",
  component: TrainingDAGWidget,
  defaultSize: { w: 4, h: 5 },
  minSize: { w: 3, h: 4 },
  description: "ML training pipeline stage flow diagram",
});

// Operations widgets
registerWidget({
  id: "pipeline-dag",
  title: "Pipeline DAG",
  category: "operations",
  component: WidgetPlaceholder,
  defaultSize: { w: 8, h: 5 },
  minSize: { w: 6, h: 4 },
});

registerWidget({
  id: "task-feed",
  title: "Task Feed",
  category: "operations",
  component: WidgetPlaceholder,
  defaultSize: { w: 4, h: 4 },
  minSize: { w: 3, h: 3 },
});

registerWidget({
  id: "broker-status",
  title: "Broker Status",
  category: "operations",
  component: WidgetPlaceholder,
  defaultSize: { w: 4, h: 3 },
  minSize: { w: 3, h: 2 },
});

registerWidget({
  id: "system-health",
  title: "System Health",
  category: "operations",
  component: WidgetPlaceholder,
  defaultSize: { w: 4, h: 3 },
  minSize: { w: 3, h: 2 },
});

// -- WP-10 Simulation Lab widgets (real implementations) --
const BacktestConfigWidget = lazy(() =>
  import("@/components/widgets/simulation/BacktestConfig").then((m) => ({
    default: m.BacktestConfig,
  })),
);
const EquityMonteCarloWidget = lazy(() =>
  import("@/components/widgets/simulation/EquityMonteCarlo").then((m) => ({
    default: m.EquityMonteCarlo,
  })),
);
const MultiTFMatrixWidget = lazy(() =>
  import("@/components/widgets/simulation/MultiTFMatrix").then((m) => ({
    default: m.MultiTFMatrix,
  })),
);
const RegimeTearsheetWidget = lazy(() =>
  import("@/components/widgets/simulation/RegimeTearsheet").then((m) => ({
    default: m.RegimeTearsheet,
  })),
);
const TradeScatterSimWidget = lazy(() =>
  import("@/components/widgets/simulation/TradeScatterSim").then((m) => ({
    default: m.TradeScatterSim,
  })),
);
const CostWaterfallWidget = lazy(() =>
  import("@/components/widgets/simulation/CostWaterfall").then((m) => ({
    default: m.CostWaterfall,
  })),
);
const WalkForwardTableWidget = lazy(() =>
  import("@/components/widgets/simulation/WalkForwardTable").then((m) => ({
    default: m.WalkForwardTable,
  })),
);
const UniverseHeatmapWidget = lazy(() =>
  import("@/components/widgets/simulation/UniverseHeatmap").then((m) => ({
    default: m.UniverseHeatmap,
  })),
);
const TopPerformersWidget = lazy(() =>
  import("@/components/widgets/simulation/TopPerformers").then((m) => ({
    default: m.TopPerformers,
  })),
);
const DSRRankingWidget = lazy(() =>
  import("@/components/widgets/simulation/DSRRanking").then((m) => ({
    default: m.DSRRanking,
  })),
);
const DrawdownSimWidget = lazy(() =>
  import("@/components/widgets/simulation/DrawdownSim").then((m) => ({
    default: m.DrawdownSim,
  })),
);
const MonthlyCalendarWidget = lazy(() =>
  import("@/components/widgets/simulation/MonthlyCalendar").then((m) => ({
    default: m.MonthlyCalendar,
  })),
);

// Simulation widgets
registerWidget({
  id: "sim-backtest-config",
  title: "Backtest Configuration",
  category: "analytics",
  component: BacktestConfigWidget,
  defaultSize: { w: 12, h: 3 },
  minSize: { w: 8, h: 2 },
  description: "Strategy, symbol, date range, timeframe selection and run controls",
});

registerWidget({
  id: "sim-equity-mc",
  title: "Equity Curve + MC Bands",
  category: "analytics",
  component: EquityMonteCarloWidget,
  defaultSize: { w: 8, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Equity curve with Monte Carlo confidence bands (5-95th percentile)",
});

registerWidget({
  id: "sim-multi-tf-matrix",
  title: "Multi-Timeframe Matrix",
  category: "analytics",
  component: MultiTFMatrixWidget,
  defaultSize: { w: 4, h: 4 },
  minSize: { w: 3, h: 3 },
  description: "Performance across timeframes (Sharpe, Win%, MaxDD, PF)",
});

registerWidget({
  id: "sim-regime-tearsheet",
  title: "Regime Tearsheet",
  category: "analytics",
  component: RegimeTearsheetWidget,
  defaultSize: { w: 6, h: 5 },
  minSize: { w: 4, h: 3 },
  description: "Regime-conditional performance with P&L contribution bars",
});

registerWidget({
  id: "sim-trade-scatter",
  title: "Trade Scatter",
  category: "analytics",
  component: TradeScatterSimWidget,
  defaultSize: { w: 6, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Holding time vs P&L scatter, colored by regime",
});

registerWidget({
  id: "sim-cost-waterfall",
  title: "Cost Waterfall",
  category: "analytics",
  component: CostWaterfallWidget,
  defaultSize: { w: 6, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Indian 6-component fee decomposition: gross to net P&L",
});

registerWidget({
  id: "sim-walk-forward",
  title: "Walk-Forward Validation",
  category: "analytics",
  component: WalkForwardTableWidget,
  defaultSize: { w: 12, h: 4 },
  minSize: { w: 6, h: 3 },
  description: "IS vs OOS Sharpe with degradation and robustness assessment",
});

registerWidget({
  id: "sim-universe-heatmap",
  title: "Universe Scan",
  category: "analytics",
  component: UniverseHeatmapWidget,
  defaultSize: { w: 12, h: 6 },
  minSize: { w: 6, h: 4 },
  description: "202 symbols x strategies Sharpe heatmap from batch backtest",
});

registerWidget({
  id: "sim-top-performers",
  title: "Top Performers",
  category: "analytics",
  component: TopPerformersWidget,
  defaultSize: { w: 6, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Sharpe vs Win Rate bubble chart of top 50 combos",
});

registerWidget({
  id: "sim-dsr-ranking",
  title: "Deflated Sharpe",
  category: "analytics",
  component: DSRRankingWidget,
  defaultSize: { w: 6, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Raw vs deflated Sharpe comparison — overfitting detector",
});

registerWidget({
  id: "sim-drawdown",
  title: "Drawdown Analysis",
  category: "analytics",
  component: DrawdownSimWidget,
  defaultSize: { w: 6, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Peak-to-trough drawdown with recovery annotations",
});

registerWidget({
  id: "sim-monthly-calendar",
  title: "Monthly Returns",
  category: "analytics",
  component: MonthlyCalendarWidget,
  defaultSize: { w: 6, h: 4 },
  minSize: { w: 4, h: 3 },
  description: "Year x Month return heatmap grid",
});
