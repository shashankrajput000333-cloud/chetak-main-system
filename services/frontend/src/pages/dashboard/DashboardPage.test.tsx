/**
 * Tests for Command Center (DashboardPage) v3.1 — widget grid layout.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import DashboardPage from "./DashboardPage";
import {
  setMockPositions,
} from "@/test/mocks/handlers";

// Mock react-grid-layout v2 (renders children directly without measuring DOM)
vi.mock("react-grid-layout", () => {
  const { createRef } = require("react");
  const ResponsiveGridLayout = ({ children }: { children: React.ReactNode }) => (
    <div data-testid="grid-layout">{children}</div>
  );
  const useContainerWidth = () => ({
    width: 1200,
    containerRef: createRef(),
    mounted: true,
    measureWidth: () => {},
  });
  return { ResponsiveGridLayout, Responsive: ResponsiveGridLayout, useContainerWidth, default: ResponsiveGridLayout };
});

// Mock the dashboard API endpoint
vi.mock("@/api/endpoints/dashboard", () => ({
  dashboardApi: {
    getSummary: vi.fn().mockResolvedValue({
      portfolio_value: 2000000,
      day_pnl: 15000,
      total_pnl: 75000,
      open_positions: 3,
      win_rate: 62.5,
      sharpe_ratio: 1.45,
      max_drawdown_pct: 4.2,
      todays_orders: 12,
      realized_pnl: 45000,
      unrealized_pnl: 30000,
    }),
    getLivePnl: vi.fn().mockResolvedValue({
      total_pnl: 75000,
      realized_pnl: 45000,
      unrealized_pnl: 30000,
      day_pnl: 15000,
      capital_deployed: 500000,
    }),
  },
}));

// Mock API client
vi.mock("@/api/client", () => ({
  default: {
    get: vi.fn().mockResolvedValue({ data: { is_active: false } }),
  },
}));

// Mock widget registry to avoid lazy-loading issues in tests
vi.mock("./widget-registry", () => {
  const { createElement } = require("react");
  const makeWidget = (name: string) => ({
    id: name,
    title: name,
    icon: () => null,
    category: "overview",
    defaultSize: { w: 6, h: 4 },
    minSize: { w: 4, h: 3 },
    supportsLinking: false,
    component: () => createElement("div", { "data-testid": `widget-${name}` }, name),
  });

  return {
    widgetRegistry: new Map(
      ["market-overview", "session-timer", "equity", "strategies", "pnl", "risk", "activity", "chart", "watchlist", "positions", "orders"]
        .map((id) => [id, makeWidget(id)]),
    ),
  };
});

// Mock workspace selector
vi.mock("./components/workspace-selector", () => ({
  WorkspaceSelector: () => <div data-testid="workspace-selector">Workspaces</div>,
}));

describe("Command Center v3.1 — Widget Grid", () => {
  beforeEach(() => {
    setMockPositions([
      { symbol: "RELIANCE", quantity: 100, avg_price_paisa: 284000, current_price_paisa: 285000, unrealized_pnl_paisa: 100000, side: "long" },
    ]);
  });

  describe("mission control layout", () => {
    it("should render the Command Center heading", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByText((_, el) => el?.tagName === "H1" && /Command Center/.test(el.textContent ?? ""))).toBeInTheDocument();
      });
    });

    it("should display system GO/NO-GO status dot", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByTestId("system-status-dot")).toBeInTheDocument();
      });
    });

    it("should show IST clock", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByTestId("ist-clock")).toBeInTheDocument();
      });
    });

    it("should display workspace selector", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByTestId("workspace-selector")).toBeInTheDocument();
      });
    });
  });

  describe("widget grid", () => {
    it("should render the grid layout container", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByTestId("grid-layout")).toBeInTheDocument();
      });
    });

    it("should render widgets from the default layout", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByTestId("widget-pnl")).toBeInTheDocument();
        expect(screen.getByTestId("widget-risk")).toBeInTheDocument();
        expect(screen.getByTestId("widget-activity")).toBeInTheDocument();
      });
    });

    it("should render market overview and session timer widgets", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByTestId("widget-market-overview")).toBeInTheDocument();
        expect(screen.getByTestId("widget-session-timer")).toBeInTheDocument();
      });
    });
  });

  describe("system footer", () => {
    it("should display service status bar", async () => {
      render(<DashboardPage />);
      await waitFor(() => {
        expect(screen.getByTestId("service-status")).toBeInTheDocument();
      });
    });
  });

  describe("no mutation controls (Glass Cockpit)", () => {
    it("should NOT have any order entry buttons", () => {
      render(<DashboardPage />);
      expect(screen.queryByText("Place Order")).not.toBeInTheDocument();
      expect(screen.queryByText("Submit")).not.toBeInTheDocument();
    });

    it("should NOT have strategy toggle switches", () => {
      render(<DashboardPage />);
      expect(screen.queryByRole("switch")).not.toBeInTheDocument();
    });

    it("should NOT have widget library or add/remove controls", () => {
      render(<DashboardPage />);
      expect(screen.queryByText("Add Widget")).not.toBeInTheDocument();
      expect(screen.queryByText("Reset Layout")).not.toBeInTheDocument();
    });
  });
});
