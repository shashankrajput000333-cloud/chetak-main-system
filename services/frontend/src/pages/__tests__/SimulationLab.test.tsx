import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen, waitFor, fireEvent } from "@/test/test-utils";
import SimulationLab from "../SimulationLab";

// Mock all simulation widget components
vi.mock("@/components/widgets/simulation/BacktestConfig", () => ({
  BacktestConfig: () => (
    <div data-testid="backtest-config">Backtest Config</div>
  ),
}));
vi.mock("@/components/widgets/simulation/EquityMonteCarlo", () => ({
  EquityMonteCarlo: () => (
    <div data-testid="equity-mc-widget">Equity MC</div>
  ),
}));
vi.mock("@/components/widgets/simulation/MultiTFMatrix", () => ({
  MultiTFMatrix: () => (
    <div data-testid="multi-tf-matrix-widget">Multi TF Matrix</div>
  ),
}));
vi.mock("@/components/widgets/simulation/RegimeTearsheet", () => ({
  RegimeTearsheet: () => (
    <div data-testid="regime-tearsheet-widget">Regime Tearsheet</div>
  ),
}));
vi.mock("@/components/widgets/simulation/TradeScatterSim", () => ({
  TradeScatterSim: () => (
    <div data-testid="trade-scatter-widget">Trade Scatter</div>
  ),
}));
vi.mock("@/components/widgets/simulation/CostWaterfall", () => ({
  CostWaterfall: () => (
    <div data-testid="cost-waterfall-widget">Cost Waterfall</div>
  ),
}));
vi.mock("@/components/widgets/simulation/WalkForwardTable", () => ({
  WalkForwardTable: () => (
    <div data-testid="walk-forward-widget">Walk Forward Table</div>
  ),
}));
vi.mock("@/components/widgets/simulation/UniverseHeatmap", () => ({
  UniverseHeatmap: () => (
    <div data-testid="universe-heatmap-widget">Universe Heatmap</div>
  ),
}));
vi.mock("@/components/widgets/simulation/TopPerformers", () => ({
  TopPerformers: () => (
    <div data-testid="top-performers-widget">Top Performers</div>
  ),
}));
vi.mock("@/components/widgets/simulation/DSRRanking", () => ({
  DSRRanking: () => (
    <div data-testid="dsr-ranking-widget">DSR Ranking</div>
  ),
}));
vi.mock("@/components/widgets/simulation/DrawdownSim", () => ({
  DrawdownSim: () => (
    <div data-testid="drawdown-sim-widget">Drawdown Sim</div>
  ),
}));
vi.mock("@/components/widgets/simulation/MonthlyCalendar", () => ({
  MonthlyCalendar: () => (
    <div data-testid="monthly-calendar-widget">Monthly Calendar</div>
  ),
}));

// Mock simulation store
let mockActiveTab = "single";
const mockSetActiveTab = vi.fn();

vi.mock("@/components/widgets/simulation/useSimulationStore", () => ({
  useSimulationStore: (
    selector: (s: {
      activeTab: string;
      setActiveTab: (t: string) => void;
    }) => unknown,
  ) =>
    selector({
      activeTab: mockActiveTab,
      setActiveTab: mockSetActiveTab,
    }),
}));

beforeEach(() => {
  vi.clearAllMocks();
  mockActiveTab = "single";
});

describe("SimulationLab Page", () => {
  it("renders the page with simulation testid", async () => {
    renderWithProviders(<SimulationLab />);
    await waitFor(() => {
      expect(screen.getByTestId("page-simulation")).toBeInTheDocument();
    });
  });

  it("renders backtest config panel", async () => {
    renderWithProviders(<SimulationLab />);
    await waitFor(() => {
      expect(screen.getByTestId("backtest-config")).toBeInTheDocument();
    });
  });

  it("renders tab navigation with 4 tabs", async () => {
    renderWithProviders(<SimulationLab />);
    await waitFor(() => {
      expect(screen.getByTestId("tab-single")).toBeInTheDocument();
      expect(screen.getByTestId("tab-universe")).toBeInTheDocument();
      expect(screen.getByTestId("tab-walkforward")).toBeInTheDocument();
      expect(screen.getByTestId("tab-statistics")).toBeInTheDocument();
    });
  });

  it("renders single backtest widgets by default", async () => {
    renderWithProviders(<SimulationLab />);
    await waitFor(() => {
      expect(screen.getByTestId("equity-mc-widget")).toBeInTheDocument();
    });
    expect(screen.getByTestId("multi-tf-matrix-widget")).toBeInTheDocument();
    expect(screen.getByTestId("trade-scatter-widget")).toBeInTheDocument();
    expect(screen.getByTestId("cost-waterfall-widget")).toBeInTheDocument();
    expect(screen.getByTestId("drawdown-sim-widget")).toBeInTheDocument();
    expect(screen.getByTestId("monthly-calendar-widget")).toBeInTheDocument();
  });

  it("renders widget cards with titles", async () => {
    renderWithProviders(<SimulationLab />);
    await waitFor(() => {
      expect(screen.getByTestId("card-equity-mc")).toBeInTheDocument();
    });
    expect(screen.getByTestId("card-cost-waterfall")).toBeInTheDocument();
  });

  it("shows tab text labels", async () => {
    renderWithProviders(<SimulationLab />);
    await waitFor(() => {
      expect(screen.getByText("Single Backtest")).toBeInTheDocument();
    });
    expect(screen.getByText("Universe Scan")).toBeInTheDocument();
    expect(screen.getByText("Walk-Forward")).toBeInTheDocument();
    expect(screen.getByText("Statistics")).toBeInTheDocument();
  });

  it("renders universe tab widgets when active", async () => {
    mockActiveTab = "universe";
    renderWithProviders(<SimulationLab />);
    await waitFor(() => {
      expect(screen.getByTestId("universe-heatmap-widget")).toBeInTheDocument();
    });
    expect(screen.getByTestId("top-performers-widget")).toBeInTheDocument();
  });

  it("renders walkforward tab widget when active", async () => {
    mockActiveTab = "walkforward";
    renderWithProviders(<SimulationLab />);
    await waitFor(() => {
      expect(screen.getByTestId("walk-forward-widget")).toBeInTheDocument();
    });
  });

  it("renders statistics tab widgets when active", async () => {
    mockActiveTab = "statistics";
    renderWithProviders(<SimulationLab />);
    await waitFor(() => {
      expect(screen.getByTestId("regime-tearsheet-widget")).toBeInTheDocument();
    });
  });
});
