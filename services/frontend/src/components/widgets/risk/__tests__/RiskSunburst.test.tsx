import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { RiskSunburst } from "../RiskSunburst";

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

describe("RiskSunburst", () => {
  it("renders loading state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<RiskSunburst />);
    expect(screen.getByTestId("risk-sunburst-chart-loading")).toBeInTheDocument();
  });

  it("renders with risk decomposition data", () => {
    mockHook.mockReturnValue({
      data: {
        risk_decomposition: {
          systematic: { market: 40, style: 20 },
          unsystematic: { stock_specific: 40 },
        },
        total_risk_pct: 100,
      },
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<RiskSunburst />);
    expect(screen.getByTestId("risk-sunburst")).toBeInTheDocument();
    expect(screen.getByTestId("treemap")).toBeInTheDocument();
  });

  it("renders with default proportions when no decomposition", () => {
    mockHook.mockReturnValue({
      data: {},
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<RiskSunburst />);
    expect(screen.getByTestId("risk-sunburst")).toBeInTheDocument();
    expect(screen.getByTestId("treemap")).toBeInTheDocument();
  });

  it("renders error state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("fail"),
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<RiskSunburst />);
    expect(screen.getByTestId("risk-sunburst-chart-error")).toBeInTheDocument();
  });
});
