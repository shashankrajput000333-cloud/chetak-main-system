import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { ExposureTreemap } from "../ExposureTreemap";

vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="responsive-container">{children}</div>
  ),
  Treemap: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="treemap">{children}</div>
  ),
  Tooltip: () => null,
}));

vi.mock("@/hooks/queries/useRisk", () => ({
  useRiskMetrics: vi.fn(),
}));

import { useRiskMetrics } from "@/hooks/queries/useRisk";
const mockHook = vi.mocked(useRiskMetrics);

beforeEach(() => {
  vi.clearAllMocks();
});

describe("ExposureTreemap", () => {
  it("renders loading state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<ExposureTreemap />);
    expect(screen.getByTestId("exposure-treemap-chart-loading")).toBeInTheDocument();
  });

  it("renders with exposure data", () => {
    mockHook.mockReturnValue({
      data: {
        exposure: [
          { strategy: "EMA", symbol: "RELIANCE", value: 50000, pnl: 1200 },
          { strategy: "EMA", symbol: "TCS", value: 30000, pnl: -400 },
          { strategy: "RSI", symbol: "INFY", value: 25000, pnl: 800 },
        ],
      },
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<ExposureTreemap />);
    expect(screen.getByTestId("exposure-treemap")).toBeInTheDocument();
    expect(screen.getByTestId("treemap")).toBeInTheDocument();
  });

  it("renders empty state when no exposure", () => {
    mockHook.mockReturnValue({
      data: { exposure: [] },
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<ExposureTreemap />);
    expect(screen.getByTestId("exposure-treemap-chart-empty")).toBeInTheDocument();
  });

  it("renders error state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("fail"),
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<ExposureTreemap />);
    expect(screen.getByTestId("exposure-treemap-chart-error")).toBeInTheDocument();
  });
});
