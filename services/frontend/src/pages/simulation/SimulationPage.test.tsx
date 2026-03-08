/**
 * Tests for SimulationPage.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import userEvent from "@testing-library/user-event";
import SimulationPage from "./SimulationPage";

// Mock EquityCurve (lightweight-charts uses canvas, unavailable in jsdom)
vi.mock("@/components/charts/EquityCurve", () => ({
  default: () => <div data-testid="equity-curve-chart" />,
}));

// Mock lightweight-charts to avoid canvas errors in jsdom
vi.mock("lightweight-charts", () => ({
  createChart: () => ({
    addSeries: () => ({
      setData: vi.fn(),
      update: vi.fn(),
      priceScale: () => ({ applyOptions: vi.fn() }),
    }),
    applyOptions: vi.fn(),
    timeScale: () => ({ fitContent: vi.fn() }),
    remove: vi.fn(),
  }),
  CandlestickSeries: {},
  HistogramSeries: {},
}));

describe("SimulationPage", () => {
  describe("rendering", () => {
    it("should render the page heading", () => {
      render(<SimulationPage />);
      expect(screen.getByText("Simulation")).toBeInTheDocument();
    });

    it("should render the Backtest tab trigger", () => {
      render(<SimulationPage />);
      expect(screen.getByRole("tab", { name: "Backtest" })).toBeInTheDocument();
    });

    it("should render the Paper Trading tab trigger", () => {
      render(<SimulationPage />);
      expect(screen.getByRole("tab", { name: "Paper Trading" })).toBeInTheDocument();
    });

    it("should render the Scanner tab trigger", () => {
      render(<SimulationPage />);
      expect(screen.getByRole("tab", { name: "Scanner" })).toBeInTheDocument();
    });

    it("should render the Portfolio tab trigger", () => {
      render(<SimulationPage />);
      expect(screen.getByRole("tab", { name: "Portfolio" })).toBeInTheDocument();
    });

    it("should render the Stress Test tab trigger", () => {
      render(<SimulationPage />);
      expect(screen.getByRole("tab", { name: "Stress Test" })).toBeInTheDocument();
    });

    it("should render the ML Backtest tab trigger", () => {
      render(<SimulationPage />);
      expect(screen.getByRole("tab", { name: "ML Backtest" })).toBeInTheDocument();
    });

    it("should show the Backtest tab as active by default", () => {
      render(<SimulationPage />);
      const tab = screen.getByRole("tab", { name: "Backtest" });
      expect(tab).toHaveAttribute("data-state", "active");
    });
  });

  describe("backtest tab (default)", () => {
    it("should display the Configuration card heading", () => {
      render(<SimulationPage />);
      expect(screen.getByText("Configuration")).toBeInTheDocument();
    });

    it("should display the Results card heading", () => {
      render(<SimulationPage />);
      expect(screen.getByText("Results")).toBeInTheDocument();
    });

    it("should display the Strategy label", () => {
      render(<SimulationPage />);
      expect(screen.getByText("Strategy")).toBeInTheDocument();
    });

    it("should display the Symbols input with correct placeholder", () => {
      render(<SimulationPage />);
      expect(screen.getByPlaceholderText("RELIANCE, TCS, INFY")).toBeInTheDocument();
    });

    it("should display the Start Date label", () => {
      render(<SimulationPage />);
      expect(screen.getByText("Start Date")).toBeInTheDocument();
    });

    it("should display the End Date label", () => {
      render(<SimulationPage />);
      expect(screen.getByText("End Date")).toBeInTheDocument();
    });

    it("should display the Initial Capital input with default value", () => {
      render(<SimulationPage />);
      const capitalInput = screen.getByLabelText("Initial Capital");
      expect(capitalInput).toHaveValue(100000);
    });

    it("should render the Run Backtest button", () => {
      render(<SimulationPage />);
      expect(screen.getByRole("button", { name: /run backtest/i })).toBeInTheDocument();
    });

    it("should show the empty results state before running", () => {
      render(<SimulationPage />);
      expect(screen.getByText("Run a backtest to see results")).toBeInTheDocument();
    });

    it("should accept input in the symbols field", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      const symbolsInput = screen.getByPlaceholderText("RELIANCE, TCS, INFY");
      await user.clear(symbolsInput);
      await user.type(symbolsInput, "RELIANCE, INFY");
      expect(symbolsInput).toHaveValue("RELIANCE, INFY");
    });
  });

  describe("paper trading tab", () => {
    it("should display the session control card when switching tabs", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Paper Trading" }));
      await waitFor(() => {
        expect(screen.getByText("Session Control")).toBeInTheDocument();
      });
    });

    it("should display Total P&L metric card", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Paper Trading" }));
      await waitFor(() => {
        expect(screen.getByText("Total P&L")).toBeInTheDocument();
      });
    });

    it("should display Equity metric card", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Paper Trading" }));
      await waitFor(() => {
        expect(screen.getByText("Equity")).toBeInTheDocument();
      });
    });

    it("should display Open Positions metric card", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Paper Trading" }));
      await waitFor(() => {
        expect(screen.getByText("Open Positions")).toBeInTheDocument();
      });
    });

    it("should display Max Drawdown metric card", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Paper Trading" }));
      await waitFor(() => {
        expect(screen.getByText("Max Drawdown")).toBeInTheDocument();
      });
    });

    it("should display Start and Stop buttons", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Paper Trading" }));
      await waitFor(() => {
        expect(screen.getByRole("button", { name: /start/i })).toBeInTheDocument();
        expect(screen.getByRole("button", { name: /stop/i })).toBeInTheDocument();
      });
    });

    it("should show No Session badge when no session is active", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Paper Trading" }));
      await waitFor(() => {
        expect(screen.getByText("No Session")).toBeInTheDocument();
      });
    });

    it("should display positions table headers", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Paper Trading" }));
      await waitFor(() => {
        expect(screen.getByText("Symbol")).toBeInTheDocument();
        expect(screen.getByText("Side")).toBeInTheDocument();
        expect(screen.getByText("Avg Price")).toBeInTheDocument();
      });
    });

    it("should display the empty positions state message", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Paper Trading" }));
      await waitFor(() => {
        expect(
          screen.getByText("Start a paper trading session to see virtual positions"),
        ).toBeInTheDocument();
      });
    });

    it("should display the Positions card heading", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Paper Trading" }));
      await waitFor(() => {
        expect(screen.getByText("Positions")).toBeInTheDocument();
      });
    });
  });

  describe("scanner tab", () => {
    it("should display the Filter Builder card heading", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Scanner" }));
      await waitFor(() => {
        expect(screen.getByText("Filter Builder")).toBeInTheDocument();
      });
    });

    it("should render the Add Filter button", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Scanner" }));
      await waitFor(() => {
        expect(screen.getByRole("button", { name: /add filter/i })).toBeInTheDocument();
      });
    });

    it("should render the Run Scan button", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Scanner" }));
      await waitFor(() => {
        expect(screen.getByRole("button", { name: /run scan/i })).toBeInTheDocument();
      });
    });

    it("should display the scanner Results card heading", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Scanner" }));
      await waitFor(() => {
        expect(screen.getByText("Results")).toBeInTheDocument();
      });
    });

    it("should display the empty scan results message", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Scanner" }));
      await waitFor(() => {
        expect(screen.getByText("Run a scan to see results")).toBeInTheDocument();
      });
    });

    it("should display scanner table column headers", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Scanner" }));
      await waitFor(() => {
        expect(screen.getByText("Last Price")).toBeInTheDocument();
        expect(screen.getByText("RSI")).toBeInTheDocument();
        expect(screen.getByText("Volume")).toBeInTheDocument();
        expect(screen.getByText("Score")).toBeInTheDocument();
      });
    });

    it("should add a filter row when Add Filter is clicked", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Scanner" }));
      await waitFor(() => {
        expect(screen.getByRole("button", { name: /add filter/i })).toBeInTheDocument();
      });
      await user.click(screen.getByRole("button", { name: /add filter/i }));
      await waitFor(() => {
        expect(screen.getByText("Indicator")).toBeInTheDocument();
        expect(screen.getByText("Operator")).toBeInTheDocument();
      });
    });
  });

  describe("portfolio tab", () => {
    it("should display Portfolio Configuration card heading", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Portfolio" }));
      await waitFor(() => {
        expect(screen.getByText("Portfolio Configuration")).toBeInTheDocument();
      });
    });

    it("should display Portfolio Results card heading", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Portfolio" }));
      await waitFor(() => {
        expect(screen.getByText("Portfolio Results")).toBeInTheDocument();
      });
    });

    it("should display the Strategies label", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Portfolio" }));
      await waitFor(() => {
        expect(screen.getByText("Strategies (select multiple)")).toBeInTheDocument();
      });
    });

    it("should display the Run Portfolio Backtest button", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Portfolio" }));
      await waitFor(() => {
        expect(screen.getByRole("button", { name: /run portfolio backtest/i })).toBeInTheDocument();
      });
    });

    it("should show empty results message before running", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Portfolio" }));
      await waitFor(() => {
        expect(screen.getByText("Select strategies and run a portfolio backtest")).toBeInTheDocument();
      });
    });

    it("should have the Run Portfolio Backtest button disabled when no strategies selected", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Portfolio" }));
      await waitFor(() => {
        expect(screen.getByRole("button", { name: /run portfolio backtest/i })).toBeDisabled();
      });
    });
  });

  describe("stress test tab", () => {
    it("should display Stress Test Configuration card heading", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Stress Test" }));
      await waitFor(() => {
        expect(screen.getByText("Stress Test Configuration")).toBeInTheDocument();
      });
    });

    it("should display Stress Results card heading", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Stress Test" }));
      await waitFor(() => {
        expect(screen.getByText("Stress Results")).toBeInTheDocument();
      });
    });

    it("should display the Scenario label", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Stress Test" }));
      await waitFor(() => {
        expect(screen.getByText("Scenario")).toBeInTheDocument();
      });
    });

    it("should display the Run Stress Test button", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Stress Test" }));
      await waitFor(() => {
        expect(screen.getByRole("button", { name: /run stress test/i })).toBeInTheDocument();
      });
    });

    it("should show empty results message before running", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Stress Test" }));
      await waitFor(() => {
        expect(screen.getByText("Select a crisis scenario and run stress test")).toBeInTheDocument();
      });
    });

    it("should have the Run Stress Test button disabled when no scenario selected", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "Stress Test" }));
      await waitFor(() => {
        expect(screen.getByRole("button", { name: /run stress test/i })).toBeDisabled();
      });
    });
  });

  describe("ml backtest tab", () => {
    it("should display ML Backtest Configuration card heading", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "ML Backtest" }));
      await waitFor(() => {
        expect(screen.getByText("ML Backtest Configuration")).toBeInTheDocument();
      });
    });

    it("should display ML vs Baseline Results card heading", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "ML Backtest" }));
      await waitFor(() => {
        expect(screen.getByText("ML vs Baseline Results")).toBeInTheDocument();
      });
    });

    it("should display the Model Type label", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "ML Backtest" }));
      await waitFor(() => {
        expect(screen.getByText("Model Type")).toBeInTheDocument();
      });
    });

    it("should display the Run ML Backtest button", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "ML Backtest" }));
      await waitFor(() => {
        expect(screen.getByRole("button", { name: /run ml backtest/i })).toBeInTheDocument();
      });
    });

    it("should show empty results message before running", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "ML Backtest" }));
      await waitFor(() => {
        expect(screen.getByText("Run ML backtest to compare enhanced vs baseline")).toBeInTheDocument();
      });
    });

    it("should have the Run ML Backtest button enabled by default", async () => {
      const user = userEvent.setup();
      render(<SimulationPage />);
      await user.click(screen.getByRole("tab", { name: "ML Backtest" }));
      await waitFor(() => {
        expect(screen.getByRole("button", { name: /run ml backtest/i })).toBeEnabled();
      });
    });
  });
});
