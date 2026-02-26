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
});
