import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen, fireEvent } from "@/test/test-utils";
import { BacktestConfig } from "../BacktestConfig";

// Mock queries
vi.mock("@/hooks/queries/useStrategies", () => ({
  useStrategies: vi.fn(() => ({
    data: [
      { id: "ema_crossover", name: "EMA Crossover", strategy_type: "ema_crossover" },
      { id: "mean_reversion", name: "Mean Reversion", strategy_type: "mean_reversion" },
    ],
    isLoading: false,
    error: null,
  })),
}));

vi.mock("@/hooks/queries/useInstruments", () => ({
  useInstruments: vi.fn(() => ({
    data: [
      { symbol: "NSE:RELIANCE", name: "Reliance" },
      { symbol: "NSE:TCS", name: "TCS" },
      { symbol: "NSE:INFY", name: "Infosys" },
    ],
    isLoading: false,
    error: null,
  })),
}));

vi.mock("@/hooks/queries/useBacktest", () => ({
  useRunBacktest: vi.fn(() => ({ mutate: vi.fn() })),
  useRunBatchBacktest: vi.fn(() => ({ mutate: vi.fn() })),
}));

// Mock simulation store
const mockStore = {
  selectedStrategy: "ema_crossover",
  setSelectedStrategy: vi.fn(),
  selectedSymbols: ["NSE:RELIANCE"],
  setSelectedSymbols: vi.fn(),
  startDate: "2025-01-01",
  setStartDate: vi.fn(),
  endDate: "2026-03-01",
  setEndDate: vi.fn(),
  timeframe: "5m" as const,
  setTimeframe: vi.fn(),
  initialCapital: 10000,
  setInitialCapital: vi.fn(),
  setBacktestResult: vi.fn(),
  setBatchResult: vi.fn(),
  isRunning: false,
  setIsRunning: vi.fn(),
};

vi.mock("../useSimulationStore", () => ({
  useSimulationStore: (selector: (s: typeof mockStore) => unknown) =>
    selector(mockStore),
}));

beforeEach(() => {
  vi.clearAllMocks();
});

describe("BacktestConfig", () => {
  it("renders config panel with testid", () => {
    renderWithProviders(<BacktestConfig />);
    expect(screen.getByTestId("backtest-config")).toBeInTheDocument();
  });

  it("renders strategy selector with options", () => {
    renderWithProviders(<BacktestConfig />);
    const select = screen.getByTestId("sim-strategy-select");
    expect(select).toBeInTheDocument();
    const options = select.querySelectorAll("option");
    expect(options).toHaveLength(2);
    expect(options[0]).toHaveTextContent("EMA Crossover");
  });

  it("renders date range inputs", () => {
    renderWithProviders(<BacktestConfig />);
    expect(screen.getByTestId("sim-start-date")).toBeInTheDocument();
    expect(screen.getByTestId("sim-end-date")).toBeInTheDocument();
  });

  it("renders timeframe buttons", () => {
    renderWithProviders(<BacktestConfig />);
    const group = screen.getByTestId("sim-timeframe-group");
    expect(group).toBeInTheDocument();
    expect(group.querySelectorAll("button")).toHaveLength(5);
  });

  it("renders capital input", () => {
    renderWithProviders(<BacktestConfig />);
    expect(screen.getByTestId("sim-capital")).toBeInTheDocument();
  });

  it("renders run buttons", () => {
    renderWithProviders(<BacktestConfig />);
    expect(screen.getByTestId("sim-run-backtest")).toBeInTheDocument();
    expect(screen.getByTestId("sim-scan-universe")).toBeInTheDocument();
  });

  it("renders symbol selection badges", () => {
    renderWithProviders(<BacktestConfig />);
    expect(screen.getByTestId("sim-symbol-list")).toBeInTheDocument();
  });

  it("calls setSelectedStrategy on change", () => {
    renderWithProviders(<BacktestConfig />);
    const select = screen.getByTestId("sim-strategy-select");
    fireEvent.change(select, { target: { value: "mean_reversion" } });
    expect(mockStore.setSelectedStrategy).toHaveBeenCalledWith("mean_reversion");
  });

  it("calls setTimeframe when clicking a timeframe button", () => {
    renderWithProviders(<BacktestConfig />);
    const group = screen.getByTestId("sim-timeframe-group");
    const buttons = group.querySelectorAll("button");
    fireEvent.click(buttons[2]); // "15m"
    expect(mockStore.setTimeframe).toHaveBeenCalledWith("15m");
  });

  it("disables run button when running", () => {
    mockStore.isRunning = true;
    renderWithProviders(<BacktestConfig />);
    expect(screen.getByTestId("sim-run-backtest")).toBeDisabled();
    mockStore.isRunning = false;
  });

  it("shows 'Running...' text when running", () => {
    mockStore.isRunning = true;
    renderWithProviders(<BacktestConfig />);
    expect(screen.getByTestId("sim-run-backtest")).toHaveTextContent("Running...");
    mockStore.isRunning = false;
  });
});
