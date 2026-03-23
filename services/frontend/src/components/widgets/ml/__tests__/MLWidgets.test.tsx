import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";

// Mock recharts — same pattern as charts.test.tsx
vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="responsive-container">{children}</div>
  ),
  AreaChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="area-chart">{children}</div>
  ),
  Area: () => null,
  LineChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="line-chart">{children}</div>
  ),
  Line: () => null,
  BarChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="bar-chart">{children}</div>
  ),
  Bar: () => null,
  Cell: () => null,
  XAxis: () => null,
  YAxis: () => null,
  Tooltip: () => null,
  CartesianGrid: () => null,
  ReferenceLine: () => null,
  Legend: () => null,
}));

// Mock react-plotly.js
vi.mock("react-plotly.js", () => ({
  default: (props: Record<string, unknown>) => (
    <div data-testid="plotly-chart" data-type="plotly">
      {JSON.stringify(props.data)}
    </div>
  ),
}));

// Mock all ML hooks
vi.mock("@/hooks/queries/useMLPipeline", () => ({
  useModelComparison: vi.fn(),
  useMLDrift: vi.fn(),
  useAnomalyState: vi.fn(),
  useFeatureImportance: vi.fn(),
  useHyperoptResults: vi.fn(),
  useRegimeState: vi.fn(),
  useMLStatus: vi.fn(),
  useTrainingPipeline: vi.fn(),
  useMLCalibration: vi.fn(),
  useMLInference: vi.fn(),
}));

vi.mock("@/hooks/queries/useStrategies", () => ({
  useStrategies: vi.fn(),
}));

vi.mock("@/hooks/queries/useSystem", () => ({
  useAutonomousModels: vi.fn(),
}));

vi.mock("@/hooks/queries/useRisk", () => ({
  useRiskMetrics: vi.fn(),
  useRegime: vi.fn(),
}));

import {
  useModelComparison,
  useMLDrift,
  useAnomalyState,
  useFeatureImportance,
  useHyperoptResults,
  useRegimeState,
  useMLStatus,
  useTrainingPipeline,
} from "@/hooks/queries/useMLPipeline";
import { useStrategies } from "@/hooks/queries/useStrategies";
import { useAutonomousModels } from "@/hooks/queries/useSystem";

import { ModelComparison } from "../ModelComparison";
import { DriftHeatmap } from "../DriftHeatmap";
import { AnomalyDistance } from "../AnomalyDistance";
import { FeatureImportance } from "../FeatureImportance";
import { ParameterSurface } from "../ParameterSurface";
import { RegimeHMM } from "../RegimeHMM";
import { ModelLifecycle } from "../ModelLifecycle";
import { TrainingDAG } from "../TrainingDAG";

const mockModelComparison = vi.mocked(useModelComparison);
const mockMLDrift = vi.mocked(useMLDrift);
const mockAnomalyState = vi.mocked(useAnomalyState);
const mockFeatureImportance = vi.mocked(useFeatureImportance);
const mockHyperoptResults = vi.mocked(useHyperoptResults);
const mockRegimeState = vi.mocked(useRegimeState);
const mockMLStatus = vi.mocked(useMLStatus);
const mockTrainingPipeline = vi.mocked(useTrainingPipeline);
const mockStrategies = vi.mocked(useStrategies);
const mockAutonomousModels = vi.mocked(useAutonomousModels);

function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
    },
  });
}

function renderWidget(ui: React.ReactElement) {
  const qc = createQueryClient();
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

// Helper to create a mock hook return value
function mockQuery(overrides: Record<string, unknown> = {}) {
  return {
    data: undefined,
    isLoading: false,
    error: null,
    refetch: vi.fn(),
    isError: false,
    isPending: false,
    isSuccess: false,
    isFetching: false,
    ...overrides,
  } as ReturnType<typeof useModelComparison>;
}

beforeEach(() => {
  vi.clearAllMocks();

  // Default: loading state for all hooks
  mockModelComparison.mockReturnValue(mockQuery({ isLoading: true }));
  mockMLDrift.mockReturnValue(mockQuery({ isLoading: true }));
  mockAnomalyState.mockReturnValue(mockQuery({ isLoading: true }));
  mockFeatureImportance.mockReturnValue(mockQuery({ isLoading: true }));
  mockHyperoptResults.mockReturnValue(mockQuery({ isLoading: true }));
  mockRegimeState.mockReturnValue(mockQuery({ isLoading: true }));
  mockMLStatus.mockReturnValue(mockQuery({ isLoading: true }));
  mockTrainingPipeline.mockReturnValue(mockQuery({ isLoading: true }));
  mockStrategies.mockReturnValue(mockQuery({ data: [], isLoading: false }) as ReturnType<typeof useStrategies>);
  mockAutonomousModels.mockReturnValue(mockQuery({ isLoading: true }));
});

// ─── ModelComparison ──────────────────────────────────────────

describe("ModelComparison", () => {
  it("renders loading state", () => {
    renderWidget(<ModelComparison />);
    expect(screen.getByTestId("model-comparison")).toBeInTheDocument();
    expect(screen.getByTestId("model-comparison-chart-loading")).toBeInTheDocument();
  });

  it("renders with model data", () => {
    mockModelComparison.mockReturnValue(
      mockQuery({
        data: {
          models: [
            { name: "XGBoost", sharpe: 1.45, is_champion: true },
            { name: "LightGBM", sharpe: 1.2, is_champion: false },
          ],
          series: [
            { date: "2026-01-01", xgboost: 1.0, lightgbm: 0.8 },
            { date: "2026-01-02", xgboost: 2.1, lightgbm: 1.5 },
          ],
          champion: "XGBoost",
        },
        isLoading: false,
      }),
    );
    renderWidget(<ModelComparison />);
    expect(screen.getByTestId("model-comparison")).toBeInTheDocument();
    expect(screen.getByTestId("line-chart")).toBeInTheDocument();
  });

  it("renders empty state when no series", () => {
    mockModelComparison.mockReturnValue(
      mockQuery({
        data: { models: [], series: [], champion: "" },
        isLoading: false,
      }),
    );
    renderWidget(<ModelComparison />);
    expect(screen.getByTestId("model-comparison-chart-empty")).toBeInTheDocument();
  });

  it("renders error state", () => {
    mockModelComparison.mockReturnValue(
      mockQuery({
        error: new Error("Network error"),
        isLoading: false,
      }),
    );
    renderWidget(<ModelComparison />);
    expect(screen.getByTestId("model-comparison-chart-error")).toBeInTheDocument();
  });
});

// ─── DriftHeatmap ─────────────────────────────────────────────

describe("DriftHeatmap", () => {
  it("renders loading state", () => {
    mockMLDrift.mockReturnValue(mockQuery({ isLoading: true }));
    renderWidget(<DriftHeatmap />);
    expect(screen.getByTestId("drift-heatmap")).toBeInTheDocument();
  });

  it("renders with drift features", () => {
    mockStrategies.mockReturnValue(
      mockQuery({
        data: [{ id: "ema_crossover", type: "ema_crossover" }],
        isLoading: false,
      }) as ReturnType<typeof useStrategies>,
    );
    mockMLDrift.mockReturnValue(
      mockQuery({
        data: {
          strategy_id: "ema_crossover",
          features: [
            { feature: "rsi_14", psi: 0.05, severity: "ok" },
            { feature: "macd_signal", psi: 0.15, severity: "warning" },
            { feature: "atr_pct", psi: 0.3, severity: "drift" },
          ],
          overall_penalty: 0.85,
        },
        isLoading: false,
      }),
    );
    renderWidget(<DriftHeatmap />);
    expect(screen.getByTestId("drift-heatmap")).toBeInTheDocument();
    // Should render the heatmap grid
    expect(screen.getByRole("grid")).toBeInTheDocument();
  });

  it("renders empty state when no features", () => {
    mockMLDrift.mockReturnValue(
      mockQuery({
        data: { features: [] },
        isLoading: false,
      }),
    );
    renderWidget(<DriftHeatmap />);
    expect(screen.getByTestId("heatmap-chart-empty")).toBeInTheDocument();
  });

  it("shows PSI legend with color indicators", () => {
    mockMLDrift.mockReturnValue(
      mockQuery({
        data: {
          features: [{ feature: "rsi", psi: 0.1 }],
        },
        isLoading: false,
      }),
    );
    renderWidget(<DriftHeatmap />);
    expect(screen.getByText(/OK/)).toBeInTheDocument();
    expect(screen.getByText(/Warning/)).toBeInTheDocument();
    expect(screen.getByText(/Drift/)).toBeInTheDocument();
  });
});

// ─── AnomalyDistance ──────────────────────────────────────────

describe("AnomalyDistance", () => {
  it("renders loading state", () => {
    renderWidget(<AnomalyDistance />);
    expect(screen.getByTestId("anomaly-distance")).toBeInTheDocument();
    expect(screen.getByTestId("anomaly-distance-chart-loading")).toBeInTheDocument();
  });

  it("renders with symbol data", () => {
    mockAnomalyState.mockReturnValue(
      mockQuery({
        data: {
          symbols: [
            {
              symbol: "NSE:RELIANCE",
              effective_threshold: 4.5,
              observations: 500,
              fpr: 0.008,
              status: "active",
            },
            {
              symbol: "NSE:TCS",
              effective_threshold: 5.0,
              observations: 300,
              fpr: 0.012,
              status: "anomaly",
            },
          ],
          total_symbols: 2,
        },
        isLoading: false,
      }),
    );
    renderWidget(<AnomalyDistance />);
    expect(screen.getByTestId("anomaly-distance")).toBeInTheDocument();
    expect(screen.getByTestId("line-chart")).toBeInTheDocument();
    // Should show summary stats
    expect(screen.getByText("Symbols:")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument();
  });

  it("renders empty state", () => {
    mockAnomalyState.mockReturnValue(
      mockQuery({
        data: { symbols: [], total_symbols: 0 },
        isLoading: false,
      }),
    );
    renderWidget(<AnomalyDistance />);
    expect(screen.getByTestId("anomaly-distance-chart-empty")).toBeInTheDocument();
  });

  it("renders error state", () => {
    mockAnomalyState.mockReturnValue(
      mockQuery({
        error: new Error("API error"),
        isLoading: false,
      }),
    );
    renderWidget(<AnomalyDistance />);
    expect(screen.getByTestId("anomaly-distance-chart-error")).toBeInTheDocument();
  });

  it("shows anomaly count highlighted", () => {
    mockAnomalyState.mockReturnValue(
      mockQuery({
        data: {
          symbols: [
            { symbol: "NSE:RELIANCE", status: "anomaly", effective_threshold: 4.5 },
          ],
          total_symbols: 1,
        },
        isLoading: false,
      }),
    );
    renderWidget(<AnomalyDistance />);
    expect(screen.getByText("Anomalies:")).toBeInTheDocument();
    // Multiple "1" values on page (Symbols: 1 and Anomalies: 1) — use getAllByText
    const ones = screen.getAllByText("1");
    expect(ones.length).toBeGreaterThanOrEqual(2);
  });
});

// ─── FeatureImportance ────────────────────────────────────────

describe("FeatureImportance", () => {
  it("renders loading state", () => {
    renderWidget(<FeatureImportance />);
    expect(screen.getByTestId("feature-importance")).toBeInTheDocument();
    expect(screen.getByTestId("feature-importance-chart-loading")).toBeInTheDocument();
  });

  it("renders bar chart with feature data", () => {
    mockFeatureImportance.mockReturnValue(
      mockQuery({
        data: {
          feature_importance: [
            { feature: "rsi_14", importance: 0.15 },
            { feature: "macd_signal", importance: 0.12 },
            { feature: "atr_pct", importance: 0.08 },
          ],
        },
        isLoading: false,
      }),
    );
    renderWidget(<FeatureImportance />);
    expect(screen.getByTestId("feature-importance")).toBeInTheDocument();
    expect(screen.getByTestId("bar-chart")).toBeInTheDocument();
  });

  it("renders empty state when no features", () => {
    mockFeatureImportance.mockReturnValue(
      mockQuery({
        data: { feature_importance: [] },
        isLoading: false,
      }),
    );
    renderWidget(<FeatureImportance />);
    expect(screen.getByTestId("feature-importance-chart-empty")).toBeInTheDocument();
  });

  it("renders error state", () => {
    mockFeatureImportance.mockReturnValue(
      mockQuery({
        error: new Error("fail"),
        isLoading: false,
      }),
    );
    renderWidget(<FeatureImportance />);
    expect(screen.getByTestId("feature-importance-chart-error")).toBeInTheDocument();
  });

  it("handles models array format", () => {
    mockFeatureImportance.mockReturnValue(
      mockQuery({
        data: {
          models: [
            {
              is_champion: true,
              feature_importance: [
                { feature: "ema_diff", importance: 0.2 },
                { feature: "vol_ratio", importance: 0.1 },
              ],
            },
          ],
        },
        isLoading: false,
      }),
    );
    renderWidget(<FeatureImportance />);
    expect(screen.getByTestId("bar-chart")).toBeInTheDocument();
  });
});

// ─── RegimeHMM ────────────────────────────────────────────────

describe("RegimeHMM", () => {
  it("renders loading state", () => {
    renderWidget(<RegimeHMM />);
    expect(screen.getByTestId("regime-hmm")).toBeInTheDocument();
    expect(screen.getByTestId("regime-hmm-chart-loading")).toBeInTheDocument();
  });

  it("renders stacked area chart with regime data", () => {
    mockRegimeState.mockReturnValue(
      mockQuery({
        data: {
          symbols: [
            { symbol: "NSE:RELIANCE", regime: "TRENDING_UP", confidence: 0.8 },
            { symbol: "NSE:TCS", regime: "LOW_VOL", confidence: 0.6 },
            { symbol: "NSE:INFY", regime: "HIGH_VOL", confidence: 0.7 },
          ],
        },
        isLoading: false,
      }),
    );
    renderWidget(<RegimeHMM />);
    expect(screen.getByTestId("regime-hmm")).toBeInTheDocument();
    expect(screen.getByTestId("area-chart")).toBeInTheDocument();
  });

  it("renders empty state when no symbols", () => {
    mockRegimeState.mockReturnValue(
      mockQuery({
        data: { symbols: [] },
        isLoading: false,
      }),
    );
    renderWidget(<RegimeHMM />);
    expect(screen.getByTestId("regime-hmm-chart-empty")).toBeInTheDocument();
  });

  it("renders error state", () => {
    mockRegimeState.mockReturnValue(
      mockQuery({
        error: new Error("fail"),
        isLoading: false,
      }),
    );
    renderWidget(<RegimeHMM />);
    expect(screen.getByTestId("regime-hmm-chart-error")).toBeInTheDocument();
  });
});

// ─── ModelLifecycle ───────────────────────────────────────────

describe("ModelLifecycle", () => {
  it("renders loading state with skeletons", () => {
    renderWidget(<ModelLifecycle />);
    expect(screen.getByTestId("model-lifecycle-loading")).toBeInTheDocument();
  });

  it("renders model cards with data", () => {
    mockMLStatus.mockReturnValue(
      mockQuery({
        data: {
          model_server: {
            champion: {
              name: "XGBoost",
              accuracy: 0.72,
              predictions: 1500,
              version: "v2.1",
            },
            challenger: {
              name: "LightGBM",
              accuracy: 0.68,
              predictions: 200,
              version: "v1.0",
            },
          },
        },
        isLoading: false,
      }),
    );
    mockAutonomousModels.mockReturnValue(
      mockQuery({ data: { models: [] }, isLoading: false }),
    );
    renderWidget(<ModelLifecycle />);
    expect(screen.getByTestId("model-lifecycle")).toBeInTheDocument();
    expect(screen.getByText("XGBoost")).toBeInTheDocument();
    expect(screen.getByText("LightGBM")).toBeInTheDocument();
    expect(screen.getByText("Champion")).toBeInTheDocument();
    expect(screen.getByText("Challenger")).toBeInTheDocument();
  });

  it("renders empty state when no models", () => {
    mockMLStatus.mockReturnValue(
      mockQuery({
        data: { model_server: {} },
        isLoading: false,
      }),
    );
    mockAutonomousModels.mockReturnValue(
      mockQuery({ data: [], isLoading: false }),
    );
    renderWidget(<ModelLifecycle />);
    expect(screen.getByTestId("model-lifecycle-empty")).toBeInTheDocument();
  });

  it("renders additional models from autonomous endpoint", () => {
    mockMLStatus.mockReturnValue(
      mockQuery({
        data: { model_server: {} },
        isLoading: false,
      }),
    );
    mockAutonomousModels.mockReturnValue(
      mockQuery({
        data: [
          { name: "CatBoost", role: "archived", accuracy: 0.65, predictions: 800 },
          { name: "Linear", role: "training", accuracy: 0, predictions: 0 },
        ],
        isLoading: false,
      }),
    );
    renderWidget(<ModelLifecycle />);
    expect(screen.getByText("CatBoost")).toBeInTheDocument();
    expect(screen.getByText("Linear")).toBeInTheDocument();
    expect(screen.getByText("Archived")).toBeInTheDocument();
    expect(screen.getByText("Training")).toBeInTheDocument();
  });

  it("shows accuracy and prediction metrics", () => {
    mockMLStatus.mockReturnValue(
      mockQuery({
        data: {
          model_server: {
            champion: {
              name: "XGBoost",
              accuracy: 0.72,
              predictions: 1500,
            },
          },
        },
        isLoading: false,
      }),
    );
    mockAutonomousModels.mockReturnValue(
      mockQuery({ data: { models: [] }, isLoading: false }),
    );
    renderWidget(<ModelLifecycle />);
    expect(screen.getByText("Accuracy")).toBeInTheDocument();
    expect(screen.getByText("Predictions")).toBeInTheDocument();
  });
});

// ─── TrainingDAG ──────────────────────────────────────────────

describe("TrainingDAG", () => {
  it("renders loading state", () => {
    renderWidget(<TrainingDAG />);
    expect(screen.getByTestId("training-dag-loading")).toBeInTheDocument();
  });

  it("renders all 7 pipeline stages", () => {
    mockTrainingPipeline.mockReturnValue(
      mockQuery({
        data: { status: "idle" },
        isLoading: false,
      }),
    );
    renderWidget(<TrainingDAG />);
    expect(screen.getByTestId("training-dag")).toBeInTheDocument();
    expect(screen.getByTestId("dag-node-data_collection")).toBeInTheDocument();
    expect(screen.getByTestId("dag-node-feature_engineering")).toBeInTheDocument();
    expect(screen.getByTestId("dag-node-labeling")).toBeInTheDocument();
    expect(screen.getByTestId("dag-node-cross_validation")).toBeInTheDocument();
    expect(screen.getByTestId("dag-node-training")).toBeInTheDocument();
    expect(screen.getByTestId("dag-node-evaluation")).toBeInTheDocument();
    expect(screen.getByTestId("dag-node-champion_selection")).toBeInTheDocument();
  });

  it("renders stage labels", () => {
    mockTrainingPipeline.mockReturnValue(
      mockQuery({
        data: {},
        isLoading: false,
      }),
    );
    renderWidget(<TrainingDAG />);
    expect(screen.getByText("Data Collection")).toBeInTheDocument();
    expect(screen.getByText("Feature Engineering")).toBeInTheDocument();
    expect(screen.getByText("Labeling")).toBeInTheDocument();
    expect(screen.getByText("Cross-Validation")).toBeInTheDocument();
    expect(screen.getByText("Training")).toBeInTheDocument();
    expect(screen.getByText("Evaluation")).toBeInTheDocument();
    expect(screen.getByText("Champion Selection")).toBeInTheDocument();
  });

  it("shows success status for completed training", () => {
    mockTrainingPipeline.mockReturnValue(
      mockQuery({
        data: {
          last_trained: "2026-03-20T10:00:00",
        },
        isLoading: false,
      }),
    );
    renderWidget(<TrainingDAG />);
    // All nodes should show "success" when training completed
    const successLabels = screen.getAllByText("success");
    expect(successLabels.length).toBe(7);
  });

  it("shows running status during active training", () => {
    mockTrainingPipeline.mockReturnValue(
      mockQuery({
        data: {
          is_training: true,
        },
        isLoading: false,
      }),
    );
    renderWidget(<TrainingDAG />);
    // First 3 stages success, 1 running, rest pending
    const successLabels = screen.getAllByText("success");
    expect(successLabels.length).toBe(3);
    expect(screen.getByText("running")).toBeInTheDocument();
    const pendingLabels = screen.getAllByText("pending");
    expect(pendingLabels.length).toBe(3);
  });

  it("handles stages array from API", () => {
    mockTrainingPipeline.mockReturnValue(
      mockQuery({
        data: {
          stages: [
            { id: "data_collection", status: "success" },
            { id: "feature_engineering", status: "success" },
            { id: "labeling", status: "failed" },
            { id: "cross_validation", status: "pending" },
            { id: "training", status: "pending" },
            { id: "evaluation", status: "pending" },
            { id: "champion_selection", status: "pending" },
          ],
        },
        isLoading: false,
      }),
    );
    renderWidget(<TrainingDAG />);
    const successLabels = screen.getAllByText("success");
    expect(successLabels.length).toBe(2);
    expect(screen.getByText("failed")).toBeInTheDocument();
  });
});

// ─── ParameterSurface ─────────────────────────────────────────

describe("ParameterSurface", () => {
  it("renders loading state", () => {
    renderWidget(<ParameterSurface />);
    expect(screen.getByTestId("parameter-surface")).toBeInTheDocument();
  });

  it("renders empty state when no trials", () => {
    mockHyperoptResults.mockReturnValue(
      mockQuery({
        data: { trials: [] },
        isLoading: false,
      }),
    );
    renderWidget(<ParameterSurface />);
    expect(screen.getByTestId("parameter-surface")).toBeInTheDocument();
  });

  it("renders error state", () => {
    mockHyperoptResults.mockReturnValue(
      mockQuery({
        error: new Error("fail"),
        isLoading: false,
      }),
    );
    renderWidget(<ParameterSurface />);
    expect(screen.getByTestId("parameter-surface-chart-error")).toBeInTheDocument();
  });
});
