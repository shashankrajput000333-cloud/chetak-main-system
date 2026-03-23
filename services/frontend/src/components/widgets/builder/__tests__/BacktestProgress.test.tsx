import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { BacktestProgress } from "../BacktestProgress";
import { useBuilderStore } from "../useBuilderStore";

// Mock API client
vi.mock("@/api/client", () => ({
  default: {
    post: vi.fn(),
    get: vi.fn(),
  },
}));

describe("BacktestProgress", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useBuilderStore.getState().reset();
  });

  it("renders nothing when no backtest result exists", () => {
    const { container } = renderWithProviders(<BacktestProgress />);
    expect(container.innerHTML).toBe("");
  });

  it("shows progress bar when backtest is running", () => {
    useBuilderStore.getState().setBacktestResult({
      taskId: "bt_123",
      status: "running",
      progress: 25,
      totalSymbols: 200,
      completedSymbols: 50,
      results: [],
    });

    renderWithProviders(<BacktestProgress />);
    expect(screen.getByTestId("backtest-progress")).toBeInTheDocument();
    expect(screen.getByTestId("backtest-progress-bar")).toBeInTheDocument();
    expect(screen.getByText(/50\/200 symbols/)).toBeInTheDocument();
  });

  it("shows status badge", () => {
    useBuilderStore.getState().setBacktestResult({
      taskId: "bt_123",
      status: "running",
      progress: 0,
      totalSymbols: 202,
      completedSymbols: 0,
      results: [],
    });

    renderWithProviders(<BacktestProgress />);
    expect(screen.getByTestId("backtest-status-badge")).toHaveTextContent("running");
  });

  it("shows error state", () => {
    useBuilderStore.getState().setBacktestResult({
      taskId: "bt_fail",
      status: "error",
      progress: 0,
      totalSymbols: 200,
      completedSymbols: 30,
      results: [],
      error: "Backtest engine unavailable",
    });

    renderWithProviders(<BacktestProgress />);
    expect(screen.getByTestId("backtest-error")).toBeInTheDocument();
    expect(screen.getByText(/Backtest engine unavailable/)).toBeInTheDocument();
  });

  it("shows results table when complete", () => {
    useBuilderStore.getState().setBacktestResult({
      taskId: "bt_done",
      status: "complete",
      progress: 100,
      totalSymbols: 200,
      completedSymbols: 200,
      results: [
        { symbol: "NSE:RELIANCE", sharpe: 2.1, dsr: 1.8, winRate: 65, totalTrades: 40, pnl: 5000, maxDrawdown: 5 },
        { symbol: "NSE:TCS", sharpe: 1.8, dsr: 1.5, winRate: 60, totalTrades: 35, pnl: 3500, maxDrawdown: 7 },
        { symbol: "NSE:INFY", sharpe: 1.5, dsr: 1.2, winRate: 55, totalTrades: 30, pnl: 2000, maxDrawdown: 8 },
      ],
    });

    renderWithProviders(<BacktestProgress />);
    expect(screen.getByTestId("backtest-results-table")).toBeInTheDocument();
    expect(screen.getByText("NSE:RELIANCE")).toBeInTheDocument();
    expect(screen.getByText("NSE:TCS")).toBeInTheDocument();
    expect(screen.getByText("NSE:INFY")).toBeInTheDocument();
  });

  it("shows deploy button when complete with results", () => {
    useBuilderStore.getState().setBacktestResult({
      taskId: "bt_done",
      status: "complete",
      progress: 100,
      totalSymbols: 10,
      completedSymbols: 10,
      results: [
        { symbol: "NSE:RELIANCE", sharpe: 2.0, dsr: 1.5, winRate: 60, totalTrades: 30, pnl: 2000, maxDrawdown: 5 },
      ],
    });

    renderWithProviders(<BacktestProgress />);
    expect(screen.getByTestId("deploy-btn")).toBeInTheDocument();
    expect(screen.getByTestId("deploy-btn")).toHaveTextContent("Deploy Top 3 (Paper)");
  });

  it("sorts results by Sharpe ratio descending", () => {
    useBuilderStore.getState().setBacktestResult({
      taskId: "bt_done",
      status: "complete",
      progress: 100,
      totalSymbols: 3,
      completedSymbols: 3,
      results: [
        { symbol: "NSE:SBIN", sharpe: 1.0, dsr: 0.8, winRate: 50, totalTrades: 20, pnl: 500, maxDrawdown: 10 },
        { symbol: "NSE:RELIANCE", sharpe: 2.5, dsr: 2.0, winRate: 70, totalTrades: 45, pnl: 8000, maxDrawdown: 3 },
        { symbol: "NSE:INFY", sharpe: 1.5, dsr: 1.2, winRate: 55, totalTrades: 30, pnl: 2000, maxDrawdown: 7 },
      ],
    });

    renderWithProviders(<BacktestProgress />);
    const rows = screen.getByTestId("backtest-results-table").querySelectorAll("tbody tr");
    // First row should be RELIANCE (highest Sharpe)
    expect(rows[0].textContent).toContain("NSE:RELIANCE");
    expect(rows[1].textContent).toContain("NSE:INFY");
    expect(rows[2].textContent).toContain("NSE:SBIN");
  });
});
