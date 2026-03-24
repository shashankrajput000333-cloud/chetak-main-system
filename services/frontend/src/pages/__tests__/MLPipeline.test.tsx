import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";

// Mock recharts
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

// Mock plotly
vi.mock("react-plotly.js", () => ({
  default: () => <div data-testid="plotly-chart" />,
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

import MLPipeline from "../MLPipeline";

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
  };
}

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/ml"]}>
        <MLPipeline />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();

  // Set all hooks to loaded-with-empty-data state
  vi.mocked(useModelComparison).mockReturnValue(
    mockQuery({ data: { models: [], series: [] }, isLoading: false }) as ReturnType<typeof useModelComparison>,
  );
  vi.mocked(useMLDrift).mockReturnValue(
    mockQuery({ data: { features: [] }, isLoading: false }) as ReturnType<typeof useMLDrift>,
  );
  vi.mocked(useAnomalyState).mockReturnValue(
    mockQuery({ data: { symbols: [], total_symbols: 0 }, isLoading: false }) as ReturnType<typeof useAnomalyState>,
  );
  vi.mocked(useFeatureImportance).mockReturnValue(
    mockQuery({ data: { feature_importance: [] }, isLoading: false }) as ReturnType<typeof useFeatureImportance>,
  );
  vi.mocked(useHyperoptResults).mockReturnValue(
    mockQuery({ data: { trials: [] }, isLoading: false }) as ReturnType<typeof useHyperoptResults>,
  );
  vi.mocked(useRegimeState).mockReturnValue(
    mockQuery({ data: { symbols: [] }, isLoading: false }) as ReturnType<typeof useRegimeState>,
  );
  vi.mocked(useMLStatus).mockReturnValue(
    mockQuery({ data: { model_server: {} }, isLoading: false }) as ReturnType<typeof useMLStatus>,
  );
  vi.mocked(useTrainingPipeline).mockReturnValue(
    mockQuery({ data: {}, isLoading: false }) as ReturnType<typeof useTrainingPipeline>,
  );
  vi.mocked(useStrategies).mockReturnValue(
    mockQuery({ data: [], isLoading: false }) as ReturnType<typeof useStrategies>,
  );
  vi.mocked(useAutonomousModels).mockReturnValue(
    mockQuery({ data: [], isLoading: false }) as ReturnType<typeof useAutonomousModels>,
  );
});

describe("MLPipeline Page", () => {
  it("renders page with data-testid", () => {
    renderPage();
    expect(screen.getByTestId("page-ml")).toBeInTheDocument();
  });

  it("renders page title", () => {
    renderPage();
    expect(screen.getByText("ML Pipeline")).toBeInTheDocument();
  });

  it("renders all 8 widget cards", () => {
    renderPage();
    expect(screen.getByTestId("widget-model-lifecycle")).toBeInTheDocument();
    expect(screen.getByTestId("widget-training-dag")).toBeInTheDocument();
    expect(screen.getByTestId("widget-model-comparison")).toBeInTheDocument();
    expect(screen.getByTestId("widget-drift-heatmap")).toBeInTheDocument();
    expect(screen.getByTestId("widget-anomaly-distance")).toBeInTheDocument();
    expect(screen.getByTestId("widget-feature-importance")).toBeInTheDocument();
    expect(screen.getByTestId("widget-parameter-surface")).toBeInTheDocument();
    expect(screen.getByTestId("widget-regime-hmm")).toBeInTheDocument();
  });

  it("renders section titles in widget cards", () => {
    renderPage();
    expect(screen.getByText("Model Lifecycle")).toBeInTheDocument();
    expect(screen.getByText("Training Pipeline")).toBeInTheDocument();
    expect(screen.getByText("Multi-Model PnL Comparison")).toBeInTheDocument();
    expect(screen.getByText("Feature Drift (PSI)")).toBeInTheDocument();
    expect(screen.getByText("Anomaly Distance")).toBeInTheDocument();
    expect(screen.getByText("Feature Importance (SHAP)")).toBeInTheDocument();
    expect(screen.getByText("Hyperparameter Surface")).toBeInTheDocument();
    expect(screen.getByText("HMM Regime State Probabilities")).toBeInTheDocument();
  });

  it("renders page description", () => {
    renderPage();
    expect(
      screen.getByText(
        /Model lifecycle · Drift detection · Anomaly monitoring · Hyperparameter/,
      ),
    ).toBeInTheDocument();
  });

  it("renders training DAG nodes", () => {
    renderPage();
    expect(screen.getByText("Data Collection")).toBeInTheDocument();
    expect(screen.getByText("Champion Selection")).toBeInTheDocument();
  });
});
