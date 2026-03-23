import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { KPICards } from "../KPICards";

const mockSummary = {
  today_pnl: 1250,
  total_equity: 1_05_000,
  win_rate: 68.5,
  sharpe_ratio: 1.45,
  pnl_history: [100, 200, -50, 300, 500, 1000, 1250],
  equity_history: [100000, 101000, 102000, 101500, 103000, 104000, 105000],
  win_rate_history: [60, 62, 65, 63, 67, 68, 68.5],
  sharpe_history: [0.8, 0.9, 1.1, 1.0, 1.2, 1.3, 1.45],
};

vi.mock("@/hooks/queries/useDashboard", () => ({
  useDashboardSummary: vi.fn(),
}));

import { useDashboardSummary } from "@/hooks/queries/useDashboard";
const mockHook = vi.mocked(useDashboardSummary);

beforeEach(() => {
  vi.clearAllMocks();
});

describe("KPICards", () => {
  it("renders loading state with skeletons", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
    } as ReturnType<typeof useDashboardSummary>);

    renderWithProviders(<KPICards />);
    const skeletons = document.querySelectorAll("[data-slot='skeleton']");
    expect(skeletons.length).toBeGreaterThan(0);
  });

  it("renders with mock data", () => {
    mockHook.mockReturnValue({
      data: mockSummary,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useDashboardSummary>);

    renderWithProviders(<KPICards />);
    expect(screen.getByTestId("kpi-cards")).toBeInTheDocument();
    expect(screen.getByTestId("kpi-today-pnl")).toBeInTheDocument();
    expect(screen.getByTestId("kpi-total-equity")).toBeInTheDocument();
    expect(screen.getByTestId("kpi-win-rate")).toBeInTheDocument();
    expect(screen.getByTestId("kpi-sharpe")).toBeInTheDocument();
  });

  it("renders error state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("Network error"),
    } as ReturnType<typeof useDashboardSummary>);

    renderWithProviders(<KPICards />);
    expect(screen.getByTestId("kpi-cards-error")).toBeInTheDocument();
    expect(screen.getByText("Failed to load KPI data")).toBeInTheDocument();
  });

  it("renders empty data gracefully with zeros", () => {
    mockHook.mockReturnValue({
      data: {},
      isLoading: false,
      error: null,
    } as ReturnType<typeof useDashboardSummary>);

    renderWithProviders(<KPICards />);
    expect(screen.getByTestId("kpi-cards")).toBeInTheDocument();
  });

  it("displays P&L with PriceFlash component", () => {
    mockHook.mockReturnValue({
      data: mockSummary,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useDashboardSummary>);

    renderWithProviders(<KPICards />);
    const priceFlashes = screen.getAllByTestId("price-flash");
    expect(priceFlashes.length).toBeGreaterThanOrEqual(1);
  });

  it("displays sparkline charts when history data available", () => {
    mockHook.mockReturnValue({
      data: mockSummary,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useDashboardSummary>);

    renderWithProviders(<KPICards />);
    const sparklines = screen.getAllByTestId("sparkline-chart");
    expect(sparklines.length).toBe(4);
  });

  it("renders card labels correctly", () => {
    mockHook.mockReturnValue({
      data: mockSummary,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useDashboardSummary>);

    renderWithProviders(<KPICards />);
    expect(screen.getByText("Today's P&L")).toBeInTheDocument();
    expect(screen.getByText("Total Equity")).toBeInTheDocument();
    expect(screen.getByText("Win Rate")).toBeInTheDocument();
    expect(screen.getByText("Sharpe Ratio")).toBeInTheDocument();
  });
});
