import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { MarginUsage } from "../MarginUsage";

vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="responsive-container">{children}</div>
  ),
  BarChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="bar-chart">{children}</div>
  ),
  Bar: () => null,
  XAxis: () => null,
  YAxis: () => null,
  Tooltip: () => null,
  CartesianGrid: () => null,
  Legend: () => null,
}));

vi.mock("@/hooks/queries/useRisk", () => ({
  useRiskMetrics: vi.fn(),
}));

import { useRiskMetrics } from "@/hooks/queries/useRisk";
const mockHook = vi.mocked(useRiskMetrics);

beforeEach(() => {
  vi.clearAllMocks();
});

describe("MarginUsage", () => {
  it("renders loading state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<MarginUsage />);
    expect(screen.getByTestId("margin-chart-loading")).toBeInTheDocument();
  });

  it("renders with segment data", () => {
    mockHook.mockReturnValue({
      data: {
        margin_by_segment: [
          { segment: "Equity", product_type: "MIS", used: 25000, available: 75000 },
          { segment: "Equity", product_type: "CNC", used: 15000, available: 85000 },
        ],
      },
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<MarginUsage />);
    expect(screen.getByTestId("margin-usage")).toBeInTheDocument();
    expect(screen.getByTestId("margin-pct")).toBeInTheDocument();
    expect(screen.getByTestId("bar-chart")).toBeInTheDocument();
  });

  it("renders with total margin when no segments", () => {
    mockHook.mockReturnValue({
      data: { margin_used: 30000, margin_available: 70000 },
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<MarginUsage />);
    expect(screen.getByTestId("margin-usage")).toBeInTheDocument();
    expect(screen.getByTestId("margin-pct")).toHaveTextContent("30.0%");
  });

  it("renders error state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("fail"),
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<MarginUsage />);
    expect(screen.getByTestId("margin-chart-error")).toBeInTheDocument();
  });

  it("handles empty data with zero values", () => {
    mockHook.mockReturnValue({
      data: {},
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<MarginUsage />);
    expect(screen.getByTestId("margin-pct")).toHaveTextContent("0.0%");
  });
});
