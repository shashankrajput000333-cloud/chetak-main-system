import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { VaRGauge } from "../VaRGauge";

vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="responsive-container">{children}</div>
  ),
  PieChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="pie-chart">{children}</div>
  ),
  Pie: () => null,
  Cell: () => null,
}));

vi.mock("@/hooks/queries/useRisk", () => ({
  useRiskMetrics: vi.fn(),
}));

import { useRiskMetrics } from "@/hooks/queries/useRisk";
const mockHook = vi.mocked(useRiskMetrics);

beforeEach(() => {
  vi.clearAllMocks();
});

describe("VaRGauge", () => {
  it("renders loading state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<VaRGauge />);
    expect(screen.getByTestId("gauge-chart-loading")).toBeInTheDocument();
  });

  it("renders with VaR data", () => {
    mockHook.mockReturnValue({
      data: { var_pct: 3.2, var_confidence: 95 },
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<VaRGauge />);
    expect(screen.getByTestId("var-gauge")).toBeInTheDocument();
    expect(screen.getByTestId("gauge-value")).toHaveTextContent("3.20%");
    expect(screen.getByText("95% Confidence")).toBeInTheDocument();
  });

  it("renders with zero data", () => {
    mockHook.mockReturnValue({
      data: {},
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<VaRGauge />);
    expect(screen.getByTestId("var-gauge")).toBeInTheDocument();
    expect(screen.getByTestId("gauge-value")).toHaveTextContent("0.00%");
  });

  it("renders error state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("API error"),
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<VaRGauge />);
    expect(screen.getByTestId("gauge-chart-error")).toBeInTheDocument();
  });
});
