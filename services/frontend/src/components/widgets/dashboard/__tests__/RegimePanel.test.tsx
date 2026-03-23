import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { RegimePanel } from "../RegimePanel";

vi.mock("@/hooks/queries/useRisk", () => ({
  useRiskMetrics: vi.fn(),
  useRegime: vi.fn(),
}));

import { useRiskMetrics, useRegime } from "@/hooks/queries/useRisk";
const mockRiskMetrics = vi.mocked(useRiskMetrics);
const mockRegime = vi.mocked(useRegime);

beforeEach(() => {
  vi.clearAllMocks();
});

describe("RegimePanel", () => {
  it("renders loading state", () => {
    mockRiskMetrics.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
    } as ReturnType<typeof useRiskMetrics>);
    mockRegime.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
    } as ReturnType<typeof useRegime>);

    renderWithProviders(<RegimePanel />);
    expect(screen.getByTestId("regime-panel-loading")).toBeInTheDocument();
  });

  it("renders with regime data", () => {
    mockRiskMetrics.mockReturnValue({
      data: { adx: 28.5, atr_pct: 1.82 },
      isLoading: false,
      error: null,
    } as ReturnType<typeof useRiskMetrics>);
    mockRegime.mockReturnValue({
      data: { regime: "TRENDING_UP", hurst: 0.72, sector_phase: "Expansion" },
      isLoading: false,
      error: null,
    } as ReturnType<typeof useRegime>);

    renderWithProviders(<RegimePanel />);
    expect(screen.getByTestId("regime-panel")).toBeInTheDocument();
    expect(screen.getByTestId("regime-badge")).toHaveTextContent("Trending Up");
    expect(screen.getByText("28.5")).toBeInTheDocument();
    expect(screen.getByText("1.82")).toBeInTheDocument();
    expect(screen.getByText("0.720")).toBeInTheDocument();
    expect(screen.getByText("Trending")).toBeInTheDocument();
    expect(screen.getByText("Expansion")).toBeInTheDocument();
  });

  it("renders error state when both hooks fail", () => {
    mockRiskMetrics.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("API error"),
    } as ReturnType<typeof useRiskMetrics>);
    mockRegime.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("API error"),
    } as ReturnType<typeof useRegime>);

    renderWithProviders(<RegimePanel />);
    expect(screen.getByTestId("regime-panel-error")).toBeInTheDocument();
  });

  it("renders NORMAL regime as default", () => {
    mockRiskMetrics.mockReturnValue({
      data: {},
      isLoading: false,
      error: null,
    } as ReturnType<typeof useRiskMetrics>);
    mockRegime.mockReturnValue({
      data: {},
      isLoading: false,
      error: null,
    } as ReturnType<typeof useRegime>);

    renderWithProviders(<RegimePanel />);
    expect(screen.getByTestId("regime-badge")).toHaveTextContent("Normal");
  });

  it("shows mean-reverting for low Hurst", () => {
    mockRiskMetrics.mockReturnValue({
      data: {},
      isLoading: false,
      error: null,
    } as ReturnType<typeof useRiskMetrics>);
    mockRegime.mockReturnValue({
      data: { regime: "LOW_VOL", hurst: 0.3 },
      isLoading: false,
      error: null,
    } as ReturnType<typeof useRegime>);

    renderWithProviders(<RegimePanel />);
    expect(screen.getByText("Mean-reverting")).toBeInTheDocument();
  });

  it("shows metric labels", () => {
    mockRiskMetrics.mockReturnValue({
      data: { adx: 20, atr_pct: 1.5 },
      isLoading: false,
      error: null,
    } as ReturnType<typeof useRiskMetrics>);
    mockRegime.mockReturnValue({
      data: { regime: "NORMAL", hurst: 0.5, sector_phase: "Neutral" },
      isLoading: false,
      error: null,
    } as ReturnType<typeof useRegime>);

    renderWithProviders(<RegimePanel />);
    expect(screen.getByText("ADX")).toBeInTheDocument();
    expect(screen.getByText("ATR%")).toBeInTheDocument();
    expect(screen.getByText("Hurst")).toBeInTheDocument();
    expect(screen.getByText("Sector Phase")).toBeInTheDocument();
  });
});
