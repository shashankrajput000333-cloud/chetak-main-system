/**
 * Tests for Strategy Monitor (StrategiesPage) v3.0.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@/test/utils/render";
import StrategiesPage from "./StrategiesPage";
import { setMockStrategies } from "@/test/mocks/handlers";

// Mock navigation
const mockNavigate = vi.fn();
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

describe("Strategy Monitor v3.0", () => {
  beforeEach(() => {
    mockNavigate.mockClear();
    setMockStrategies([
      {
        id: "strat-001",
        name: "EMA Crossover",
        description: "Simple EMA crossover strategy",
        type: "momentum",
        status: "active",
        parameters: { fast_period: 9, slow_period: 21 },
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
      {
        id: "strat-002",
        name: "Bollinger Breakout",
        description: "Bollinger band breakout",
        type: "mean_reversion",
        status: "warming",
        parameters: { lookback: 20, std_dev: 2 },
        created_at: "2026-01-02T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
      },
    ]);
  });

  it("should render Strategy Monitor heading", () => {
    render(<StrategiesPage />);
    expect(screen.getByText("Strategy Monitor")).toBeInTheDocument();
  });

  it("should render strategy cards", async () => {
    render(<StrategiesPage />);
    await waitFor(() => {
      expect(screen.getByText("EMA Crossover")).toBeInTheDocument();
      expect(screen.getByText("Bollinger Breakout")).toBeInTheDocument();
    });
  });

  it("should show status indicator on cards", async () => {
    render(<StrategiesPage />);
    await waitFor(() => {
      // Cards show Enabled/Disabled badges as status indicators
      const badges = screen.getAllByText(/Enabled|Disabled/);
      expect(badges.length).toBeGreaterThanOrEqual(2);
    });
  });

  it("should show strategy type grouping (E2)", async () => {
    render(<StrategiesPage />);
    await waitFor(() => {
      // "Momentum" appears as group heading AND card type — both present = grouping works
      const matches = screen.getAllByText(/momentum/i);
      expect(matches.length).toBeGreaterThanOrEqual(2);
    });
  });

  it("should NOT have create strategy button (moved to AI Chat)", () => {
    render(<StrategiesPage />);
    expect(screen.queryByText("Create")).not.toBeInTheDocument();
    expect(screen.queryByText("Create Strategy")).not.toBeInTheDocument();
    expect(screen.queryByText("New Strategy")).not.toBeInTheDocument();
  });

  it("should NOT have enable/disable switches", () => {
    render(<StrategiesPage />);
    expect(screen.queryByRole("switch")).not.toBeInTheDocument();
  });

  it("should NOT have delete buttons", () => {
    render(<StrategiesPage />);
    expect(screen.queryByText("Delete")).not.toBeInTheDocument();
  });

  it("should NOT have view toggle (card/table)", () => {
    render(<StrategiesPage />);
    expect(screen.queryByRole("radio")).not.toBeInTheDocument();
  });

  it("should navigate to strategy detail on card click", async () => {
    render(<StrategiesPage />);
    await waitFor(() => {
      expect(screen.getByText("EMA Crossover")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText("EMA Crossover"));
    expect(mockNavigate).toHaveBeenCalledWith("/strategies/strat-001");
  });

  describe("empty state", () => {
    it("should show empty message when no strategies", async () => {
      setMockStrategies([]);
      render(<StrategiesPage />);
      await waitFor(() => {
        expect(screen.getByText(/no strategies loaded/i)).toBeInTheDocument();
      });
    });
  });
});
