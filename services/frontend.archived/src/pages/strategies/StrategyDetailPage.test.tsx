/**
 * Tests for Strategy Detail page v3.0 (read-only tearsheet).
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import StrategyDetailPage from "./StrategyDetailPage";

// Mock useParams
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return {
    ...actual,
    useParams: () => ({ id: "strat-001" }),
    useNavigate: () => vi.fn(),
  };
});

// Mock APIs
vi.mock("@/lib/api", () => ({
  strategiesApi: {
    get: vi.fn().mockResolvedValue({
      data: {
        id: "strat-001",
        name: "EMA Crossover",
        type: "momentum",
        status: "active",
        enabled: true,
        symbols: ["NSE:RELIANCE", "NSE:TCS"],
        parameters: { fast_period: 9, slow_period: 21 },
      },
    }),
    getMetrics: vi.fn().mockResolvedValue({
      data: { total_pnl: 5000, win_rate: 65, total_trades: 20 },
    }),
  },
  tradingApi: {
    listPositions: vi.fn().mockResolvedValue({ data: [] }),
  },
  orchestratorApi: {},
}));

vi.mock("@/api/endpoints/ml", () => ({
  mlApi: {
    getInferences: vi.fn().mockResolvedValue({ data: { records: [] } }),
    getDrift: vi.fn().mockResolvedValue({ data: { overall_penalty: 0.2 } }),
  },
}));

vi.mock("@/api/endpoints/analytics", () => ({
  analyticsApi: {
    getByStrategy: vi.fn().mockResolvedValue({ strategies: [] }),
  },
}));

// Mock chart components
vi.mock("@/components/charts/EquityCurve", () => ({
  default: () => <div data-testid="equity-curve">Equity Curve</div>,
}));

vi.mock("@/components/ui/spark-chart", () => ({
  SparkChart: () => <div data-testid="spark-chart">Spark</div>,
}));

vi.mock("@/components/trading/signal-reasoning", () => ({
  SignalReasoning: () => <div data-testid="signal-card">Signal</div>,
}));

describe("Strategy Detail v3.0", () => {
  it("should render strategy name", async () => {
    render(<StrategyDetailPage />);
    await waitFor(() => {
      expect(screen.getByText("EMA Crossover")).toBeInTheDocument();
    }, { timeout: 3000 });
  });

  it("should render status badge", async () => {
    render(<StrategyDetailPage />);
    await waitFor(() => {
      expect(screen.getByText("active")).toBeInTheDocument();
    }, { timeout: 3000 });
  });

  it("should render configuration section", async () => {
    render(<StrategyDetailPage />);
    await waitFor(() => {
      expect(screen.getByText("Configuration")).toBeInTheDocument();
    }, { timeout: 3000 });
  });

  it("should render P&L Curve section", async () => {
    render(<StrategyDetailPage />);
    await waitFor(() => {
      expect(screen.getByText("P&L Curve")).toBeInTheDocument();
    }, { timeout: 3000 });
  });

  it("should render Signal History section", async () => {
    render(<StrategyDetailPage />);
    await waitFor(() => {
      expect(screen.getByText("Signal History")).toBeInTheDocument();
    }, { timeout: 3000 });
  });

  describe("no mutation controls (Glass Cockpit)", () => {
    it("should NOT have Deploy button", async () => {
      render(<StrategyDetailPage />);
      await waitFor(() => {
        expect(screen.getByText("EMA Crossover")).toBeInTheDocument();
      }, { timeout: 3000 });
      expect(screen.queryByText("Deploy")).not.toBeInTheDocument();
    });

    it("should NOT have Pause button", async () => {
      render(<StrategyDetailPage />);
      await waitFor(() => {
        expect(screen.getByText("EMA Crossover")).toBeInTheDocument();
      }, { timeout: 3000 });
      expect(screen.queryByText("Pause")).not.toBeInTheDocument();
    });

    it("should NOT have Resume button", async () => {
      render(<StrategyDetailPage />);
      await waitFor(() => {
        expect(screen.getByText("EMA Crossover")).toBeInTheDocument();
      }, { timeout: 3000 });
      expect(screen.queryByText("Resume")).not.toBeInTheDocument();
    });

    it("should NOT have Undeploy button", async () => {
      render(<StrategyDetailPage />);
      await waitFor(() => {
        expect(screen.getByText("EMA Crossover")).toBeInTheDocument();
      }, { timeout: 3000 });
      expect(screen.queryByText("Undeploy")).not.toBeInTheDocument();
    });

    it("should NOT have PIN challenge", async () => {
      render(<StrategyDetailPage />);
      await waitFor(() => {
        expect(screen.getByText("EMA Crossover")).toBeInTheDocument();
      }, { timeout: 3000 });
      expect(screen.queryByText("Enter Trading PIN")).not.toBeInTheDocument();
    });

    it("should show AI Chat guidance", async () => {
      render(<StrategyDetailPage />);
      await waitFor(() => {
        expect(screen.getByText(/use ai chat/i)).toBeInTheDocument();
      }, { timeout: 3000 });
    });
  });
});
