import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { EquityCurveWidget } from "../EquityCurveWidget";

vi.mock("@/hooks/queries/useDashboard", () => ({
  useDashboardSummary: vi.fn(),
}));

// Mock recharts to avoid ResizeObserver issues in tests
vi.mock("recharts", () => ({
  AreaChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-area-chart">{children}</div>
  ),
  Area: () => null,
  XAxis: () => null,
  YAxis: () => null,
  Tooltip: () => null,
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="mock-responsive-container">{children}</div>
  ),
  CartesianGrid: () => null,
}));

import { useDashboardSummary } from "@/hooks/queries/useDashboard";
const mockHook = vi.mocked(useDashboardSummary);

beforeEach(() => {
  vi.clearAllMocks();
});

describe("EquityCurveWidget", () => {
  it("renders loading state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useDashboardSummary>);

    renderWithProviders(<EquityCurveWidget />);
    expect(screen.getByTestId("equity-curve-widget")).toBeInTheDocument();
    expect(screen.getByTestId("equity-curve-loading")).toBeInTheDocument();
  });

  it("renders with equity curve data", () => {
    mockHook.mockReturnValue({
      data: {
        equity_curve: [
          { date: "2026-03-01", value: 100000 },
          { date: "2026-03-02", value: 101000 },
          { date: "2026-03-03", value: 102500 },
        ],
      },
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useDashboardSummary>);

    renderWithProviders(<EquityCurveWidget />);
    expect(screen.getByTestId("equity-curve-widget")).toBeInTheDocument();
    expect(screen.getByTestId("equity-curve")).toBeInTheDocument();
  });

  it("renders empty state when no equity curve data", () => {
    mockHook.mockReturnValue({
      data: { equity_curve: [] },
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useDashboardSummary>);

    renderWithProviders(<EquityCurveWidget />);
    expect(screen.getByTestId("equity-curve-empty")).toBeInTheDocument();
    expect(screen.getByText("No data available")).toBeInTheDocument();
  });

  it("renders error state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("Server error"),
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useDashboardSummary>);

    renderWithProviders(<EquityCurveWidget />);
    expect(screen.getByTestId("equity-curve-error")).toBeInTheDocument();
    expect(screen.getByText("Failed to load chart data")).toBeInTheDocument();
  });

  it("renders empty state when data has no equity_curve key", () => {
    mockHook.mockReturnValue({
      data: {},
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useDashboardSummary>);

    renderWithProviders(<EquityCurveWidget />);
    expect(screen.getByTestId("equity-curve-empty")).toBeInTheDocument();
  });
});
