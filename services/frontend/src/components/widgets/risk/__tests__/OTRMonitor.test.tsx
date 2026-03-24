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
  useOTR: vi.fn(),
}));

import { useOTR } from "@/hooks/queries/useRisk";
const mockHook = vi.mocked(useOTR);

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
    } as unknown as ReturnType<typeof useOTR>);

    renderWithProviders(<OTRMonitor />);
    expect(screen.getByTestId("otr-chart-loading")).toBeInTheDocument();
  });

  it("renders with OTR data below limit", () => {
    mockHook.mockReturnValue({
      data: {
        current_otr: 12,
        threshold: 50,
        status: "ok",
        orders_sent: 120,
        orders_filled: 10,
      },
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useOTR>);

    renderWithProviders(<OTRMonitor />);
    expect(screen.getByTestId("otr-monitor")).toBeInTheDocument();
    expect(screen.getByTestId("otr-current")).toHaveTextContent("12 / 50");
    expect(screen.getByTestId("line-chart")).toBeInTheDocument();
  });

  it("renders with OTR data at limit", () => {
    mockHook.mockReturnValue({
      data: { current_otr: 50 },
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useOTR>);

    renderWithProviders(<OTRMonitor />);
    expect(screen.getByTestId("otr-current")).toHaveTextContent("50 / 50");
  });

  it("renders error state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("fail"),
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useOTR>);

    renderWithProviders(<OTRMonitor />);
    expect(screen.getByTestId("otr-chart-error")).toBeInTheDocument();
  });

  it("handles empty data with zero count", () => {
    mockHook.mockReturnValue({
      data: {},
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useOTR>);

    renderWithProviders(<OTRMonitor />);
    expect(screen.getByTestId("otr-current")).toHaveTextContent("0 / 50");
  });
});
