/**
 * Tests for StrategiesPage.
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

describe("StrategiesPage", () => {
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
        name: "Mean Reversion",
        description: "Bollinger band mean reversion",
        type: "mean_reversion",
        status: "inactive",
        parameters: { lookback: 20, std_dev: 2 },
        created_at: "2026-01-02T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
      },
    ]);
  });

  describe("rendering", () => {
    it("should render the page heading", () => {
      render(<StrategiesPage />);
      expect(screen.getByText("Strategies")).toBeInTheDocument();
    });

    it("should render the create button", () => {
      render(<StrategiesPage />);
      expect(screen.getByText("Create")).toBeInTheDocument();
    });

    it("should render strategy cards by default", async () => {
      render(<StrategiesPage />);
      await waitFor(() => {
        expect(screen.getByText("EMA Crossover")).toBeInTheDocument();
        expect(screen.getByText("Mean Reversion")).toBeInTheDocument();
      });
    });

    it("should display strategy type badges", async () => {
      render(<StrategiesPage />);
      await waitFor(() => {
        expect(screen.getByText("momentum")).toBeInTheDocument();
        expect(screen.getByText("mean reversion")).toBeInTheDocument();
      });
    });
  });

  describe("empty state", () => {
    it("should show empty message when no strategies", async () => {
      setMockStrategies([]);
      render(<StrategiesPage />);
      await waitFor(() => {
        expect(screen.getByText(/no strategies yet/i)).toBeInTheDocument();
      });
    });
  });

  describe("view toggle", () => {
    it("should render both card and table toggle buttons", () => {
      render(<StrategiesPage />);
      // Toggle group items are rendered
      const toggleItems = screen.getAllByRole("radio");
      expect(toggleItems.length).toBeGreaterThanOrEqual(2);
    });
  });

  describe("navigation", () => {
    it("should navigate to strategy detail on card click", async () => {
      render(<StrategiesPage />);
      await waitFor(() => {
        expect(screen.getByText("EMA Crossover")).toBeInTheDocument();
      });
      // Card click navigates to detail
      fireEvent.click(screen.getByText("EMA Crossover"));
      expect(mockNavigate).toHaveBeenCalledWith("/strategies/strat-001");
    });
  });

  describe("create modal", () => {
    it("should open create modal on button click", async () => {
      render(<StrategiesPage />);
      fireEvent.click(screen.getByText("Create"));
      // Modal should open — look for form elements
      await waitFor(() => {
        // The CreateStrategyModal should render (either dialog title or form)
        const dialog = document.querySelector("[role='dialog']");
        expect(dialog || screen.queryByText(/create strategy/i)).toBeTruthy();
      });
    });
  });
});
