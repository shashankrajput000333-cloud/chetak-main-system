/**
 * Tests for Zone 4-5: Simulate pages + E8 SEBI Compliance + E10 Latency Waterfall.
 * 20 tests total.
 */
import { describe, it, expect, beforeEach } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import { http, HttpResponse } from "msw";
import { server } from "@/test/mocks/server";
import BacktestResultsPage from "../backtest/BacktestResultsPage";
import PortfolioBacktestPage from "../backtest/PortfolioBacktestPage";
import StressTestPage from "../backtest/StressTestPage";
import MlBacktestPage from "../backtest/MlBacktestPage";
import ScannerResultsPage from "../scanner/ScannerResultsPage";
import SebiCompliance, {
  type SebiComplianceData,
} from "@/components/trading/sebi-compliance";
import LatencyWaterfall, {
  type LatencyData,
} from "@/components/trading/latency-waterfall";

// ─── BacktestResultsPage ──────────────────────────────────────

describe("BacktestResultsPage", () => {
  beforeEach(() => {
    server.use(
      http.get("/api/v1/backtest/results", () => {
        return new HttpResponse(null, { status: 404 });
      }),
    );
  });

  it("renders page title", () => {
    render(<BacktestResultsPage />);
    expect(screen.getByText("Backtest Results")).toBeInTheDocument();
  });

  it("shows empty state message when no data", async () => {
    render(<BacktestResultsPage />);
    await waitFor(() => {
      expect(
        screen.getByText(/use ai chat to run backtests/i),
      ).toBeInTheDocument();
    });
  });

  it("has correct data-testid", () => {
    render(<BacktestResultsPage />);
    expect(screen.getByTestId("backtest-results-page")).toBeInTheDocument();
  });
});

// ─── PortfolioBacktestPage ────────────────────────────────────

describe("PortfolioBacktestPage", () => {
  beforeEach(() => {
    server.use(
      http.get("/api/v1/backtest/portfolio/results", () => {
        return new HttpResponse(null, { status: 404 });
      }),
    );
  });

  it("renders page title", () => {
    render(<PortfolioBacktestPage />);
    expect(screen.getByText("Portfolio Backtest")).toBeInTheDocument();
  });

  it("shows empty state message when no data", async () => {
    render(<PortfolioBacktestPage />);
    await waitFor(() => {
      expect(
        screen.getByText(/use ai chat to run portfolio backtest/i),
      ).toBeInTheDocument();
    });
  });

  it("has correct data-testid", () => {
    render(<PortfolioBacktestPage />);
    expect(screen.getByTestId("portfolio-backtest-page")).toBeInTheDocument();
  });
});

// ─── StressTestPage ───────────────────────────────────────────

describe("StressTestPage", () => {
  beforeEach(() => {
    server.use(
      http.get("/api/v1/risk/stress-test", () => {
        return HttpResponse.json({ portfolio_value: 0, results: [] });
      }),
    );
  });

  it("renders page title", () => {
    render(<StressTestPage />);
    expect(screen.getByText("Stress Test")).toBeInTheDocument();
  });

  it("shows empty state message when no data", async () => {
    render(<StressTestPage />);
    await waitFor(() => {
      expect(
        screen.getByText(/use ai chat to run stress tests/i),
      ).toBeInTheDocument();
    });
  });

  it("has correct data-testid", () => {
    render(<StressTestPage />);
    expect(screen.getByTestId("stress-test-page")).toBeInTheDocument();
  });
});

// ─── MlBacktestPage ──────────────────────────────────────────

describe("MlBacktestPage", () => {
  beforeEach(() => {
    server.use(
      http.get("/api/v1/backtest/ml/results", () => {
        return new HttpResponse(null, { status: 404 });
      }),
    );
  });

  it("renders page title", () => {
    render(<MlBacktestPage />);
    expect(screen.getByText("ML Backtest")).toBeInTheDocument();
  });

  it("shows empty state message when no data", async () => {
    render(<MlBacktestPage />);
    await waitFor(() => {
      expect(
        screen.getByText(/use ai chat to run ml backtest/i),
      ).toBeInTheDocument();
    });
  });

  it("has correct data-testid", () => {
    render(<MlBacktestPage />);
    expect(screen.getByTestId("ml-backtest-page")).toBeInTheDocument();
  });
});

// ─── ScannerResultsPage ──────────────────────────────────────

describe("ScannerResultsPage", () => {
  beforeEach(() => {
    server.use(
      http.get("/api/v1/market-data/scanner/premarket", () => {
        return HttpResponse.json([]);
      }),
    );
  });

  it("renders page title", () => {
    render(<ScannerResultsPage />);
    expect(screen.getByText("Scanner Results")).toBeInTheDocument();
  });

  it("shows empty state message when no data", async () => {
    render(<ScannerResultsPage />);
    await waitFor(() => {
      expect(
        screen.getByText(/use ai chat to run scanner/i),
      ).toBeInTheDocument();
    });
  });

  it("has correct data-testid", () => {
    render(<ScannerResultsPage />);
    expect(screen.getByTestId("scanner-results-page")).toBeInTheDocument();
  });
});

// ─── SebiCompliance (E8) ──────────────────────────────────────

describe("SebiCompliance", () => {
  const allGreen: SebiComplianceData = {
    algoIdCompliant: true,
    otrStatus: "ok",
    otrValue: 12.5,
    killSwitchReady: true,
    dailyLossStatus: "ok",
    dailyLossPct: 0.5,
  };

  const critical: SebiComplianceData = {
    algoIdCompliant: false,
    otrStatus: "critical",
    otrValue: 55.0,
    killSwitchReady: false,
    dailyLossStatus: "critical",
    dailyLossPct: 4.2,
  };

  it("renders compliance card", () => {
    render(<SebiCompliance data={allGreen} />);
    expect(screen.getByText("Compliance Status")).toBeInTheDocument();
  });

  it("shows all green when compliant", () => {
    render(<SebiCompliance data={allGreen} />);
    expect(screen.getByTestId("compliance-light")).toHaveTextContent(
      "All Clear",
    );
  });

  it("shows red when critical", () => {
    render(<SebiCompliance data={critical} />);
    expect(screen.getByTestId("compliance-light")).toHaveTextContent(
      "Critical",
    );
  });
});

// ─── LatencyWaterfall (E10) ───────────────────────────────────

describe("LatencyWaterfall", () => {
  const latencyData: LatencyData = {
    feedArrival: 2.1,
    strategyCompute: 5.3,
    orderGeneration: 1.2,
    brokerSubmit: 8.4,
    exchangeConfirm: 15.0,
  };

  it("renders latency breakdown", () => {
    render(
      <LatencyWaterfall
        data={latencyData}
        percentiles={{ p50: 28, p95: 45, p99: 82 }}
      />,
    );
    expect(screen.getByText("Tick-to-Trade Latency")).toBeInTheDocument();
    expect(screen.getByText("Total latency")).toBeInTheDocument();
  });

  it("has correct data-testid", () => {
    render(<LatencyWaterfall data={latencyData} />);
    expect(screen.getByTestId("latency-waterfall")).toBeInTheDocument();
  });
});
