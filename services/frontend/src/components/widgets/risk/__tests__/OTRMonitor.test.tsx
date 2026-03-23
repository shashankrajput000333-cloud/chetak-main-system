import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { OTRMonitor } from "../OTRMonitor";

vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="responsive-container">{children}</div>
  ),
  LineChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="line-chart">{children}</div>
  ),
  Line: () => null,
  XAxis: () => null,
  YAxis: () => null,
  ReferenceLine: () => <div data-testid="reference-line" />,
  Tooltip: () => null,
  CartesianGrid: () => null,
}));

vi.mock("@/hooks/queries/useRisk", () => ({
  useRiskMetrics: vi.fn(),
}));

import { useRiskMetrics } from "@/hooks/queries/useRisk";
const mockHook = vi.mocked(useRiskMetrics);

beforeEach(() => {
  vi.clearAllMocks();
});

describe("OTRMonitor", () => {
  it("renders loading state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<OTRMonitor />);
    expect(screen.getByTestId("otr-chart-loading")).toBeInTheDocument();
  });

  it("renders with OTR data below limit", () => {
    mockHook.mockReturnValue({
      data: {
        otr_count: 12,
        otr_history: [
          { timestamp: Date.now() - 60000, count: 8 },
          { timestamp: Date.now() - 30000, count: 10 },
          { timestamp: Date.now(), count: 12 },
        ],
      },
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<OTRMonitor />);
    expect(screen.getByTestId("otr-monitor")).toBeInTheDocument();
    expect(screen.getByTestId("otr-current")).toHaveTextContent("12 / 50");
    expect(screen.getByTestId("line-chart")).toBeInTheDocument();
  });

  it("renders with OTR data at limit", () => {
    mockHook.mockReturnValue({
      data: { otr_count: 50 },
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<OTRMonitor />);
    expect(screen.getByTestId("otr-current")).toHaveTextContent("50 / 50");
  });

  it("renders error state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("fail"),
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<OTRMonitor />);
    expect(screen.getByTestId("otr-chart-error")).toBeInTheDocument();
  });

  it("handles empty data with zero count", () => {
    mockHook.mockReturnValue({
      data: {},
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<OTRMonitor />);
    expect(screen.getByTestId("otr-current")).toHaveTextContent("0 / 50");
  });
});
