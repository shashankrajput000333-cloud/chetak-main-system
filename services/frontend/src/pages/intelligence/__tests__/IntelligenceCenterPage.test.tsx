import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import IntelligenceCenterPage from "../IntelligenceCenterPage";

// Mock the API
vi.mock("@/lib/api", () => ({
  intelligenceApi: {
    getLeaderboard: vi.fn().mockResolvedValue({ data: [] }),
    getAllocation: vi.fn().mockResolvedValue({
      data: {
        total_budget: 500000,
        active_capital: 0,
        cash: 500000,
        by_strategy_type: {},
        regime: "unknown",
      },
    }),
    getMlComparison: vi.fn().mockResolvedValue({ data: [] }),
    getAutopilotLog: vi.fn().mockResolvedValue({ data: [] }),
  },
}));

// Mock recharts to avoid SSR issues in tests
vi.mock("recharts", () => ({
  PieChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="pie-chart">{children}</div>
  ),
  Pie: () => null,
  Cell: () => null,
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div>{children}</div>
  ),
  Tooltip: () => null,
  Legend: () => null,
}));

function renderWithProviders(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("IntelligenceCenterPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders page title", () => {
    renderWithProviders(<IntelligenceCenterPage />);
    expect(screen.getByText("Intelligence Center")).toBeInTheDocument();
  });

  it("renders leaderboard section", () => {
    renderWithProviders(<IntelligenceCenterPage />);
    expect(
      screen.getByText(/Strategy × Symbol Leaderboard/),
    ).toBeInTheDocument();
  });

  it("renders allocation section after data loads", async () => {
    renderWithProviders(<IntelligenceCenterPage />);
    await waitFor(() => {
      expect(screen.getByText("Capital Allocation")).toBeInTheDocument();
    });
  });

  it("renders ML comparison section", () => {
    renderWithProviders(<IntelligenceCenterPage />);
    expect(screen.getByText("ML Model Comparison")).toBeInTheDocument();
  });

  it("renders autopilot log section", () => {
    renderWithProviders(<IntelligenceCenterPage />);
    expect(screen.getByText("Auto-Pilot Decision Log")).toBeInTheDocument();
  });

  it("shows empty state for leaderboard after data loads", async () => {
    renderWithProviders(<IntelligenceCenterPage />);
    await waitFor(() => {
      expect(
        screen.getByText(/No autopilot data yet/),
      ).toBeInTheDocument();
    });
  });

  it("shows empty state for ML models", () => {
    renderWithProviders(<IntelligenceCenterPage />);
    expect(screen.getByText("No ML models active")).toBeInTheDocument();
  });

  it("shows empty state for decision log", () => {
    renderWithProviders(<IntelligenceCenterPage />);
    expect(screen.getByText(/No decisions yet/)).toBeInTheDocument();
  });
});
