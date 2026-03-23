import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { CorrelationHeatmap } from "../CorrelationHeatmap";

vi.mock("@/hooks/queries/useRisk", () => ({
  useCorrelations: vi.fn(),
}));

import { useCorrelations } from "@/hooks/queries/useRisk";
const mockHook = vi.mocked(useCorrelations);

beforeEach(() => {
  vi.clearAllMocks();
});

describe("CorrelationHeatmap", () => {
  it("renders loading state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useCorrelations>);

    renderWithProviders(<CorrelationHeatmap />);
    expect(screen.getByTestId("heatmap-chart-loading")).toBeInTheDocument();
  });

  it("renders with correlation matrix", () => {
    mockHook.mockReturnValue({
      data: {
        symbols: ["RELIANCE", "TCS", "INFY"],
        matrix: [
          [1.0, 0.65, 0.42],
          [0.65, 1.0, 0.78],
          [0.42, 0.78, 1.0],
        ],
      },
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useCorrelations>);

    renderWithProviders(<CorrelationHeatmap />);
    expect(screen.getByTestId("correlation-heatmap")).toBeInTheDocument();
    expect(screen.getByRole("grid")).toBeInTheDocument();
    // Check a cell value
    expect(screen.getByTitle("RELIANCE / TCS: 0.65")).toBeInTheDocument();
  });

  it("renders empty state when no data", () => {
    mockHook.mockReturnValue({
      data: { symbols: [], matrix: [] },
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useCorrelations>);

    renderWithProviders(<CorrelationHeatmap />);
    expect(screen.getByTestId("heatmap-chart-empty")).toBeInTheDocument();
  });

  it("renders error state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("Network error"),
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useCorrelations>);

    renderWithProviders(<CorrelationHeatmap />);
    expect(screen.getByTestId("heatmap-chart-error")).toBeInTheDocument();
  });
});
