import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { AdaptiveRiskState } from "../AdaptiveRiskState";

vi.mock("@/hooks/queries/useRisk", () => ({
  useRiskMetrics: vi.fn(),
}));

import { useRiskMetrics } from "@/hooks/queries/useRisk";
const mockHook = vi.mocked(useRiskMetrics);

beforeEach(() => {
  vi.clearAllMocks();
});

describe("AdaptiveRiskState", () => {
  it("renders loading state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<AdaptiveRiskState />);
    expect(screen.getByTestId("adaptive-risk-loading")).toBeInTheDocument();
  });

  it("renders all 4 states with NORMAL active", () => {
    mockHook.mockReturnValue({
      data: { risk_state: "NORMAL" },
      isLoading: false,
      error: null,
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<AdaptiveRiskState />);
    expect(screen.getByTestId("adaptive-risk-state")).toBeInTheDocument();
    expect(screen.getByTestId("risk-state-relaxed")).toBeInTheDocument();
    expect(screen.getByTestId("risk-state-normal")).toBeInTheDocument();
    expect(screen.getByTestId("risk-state-cautious")).toBeInTheDocument();
    expect(screen.getByTestId("risk-state-defensive")).toBeInTheDocument();
    expect(screen.getByTestId("risk-state-active-badge")).toHaveTextContent("ACTIVE");
  });

  it("renders with DEFENSIVE state active", () => {
    mockHook.mockReturnValue({
      data: { risk_state: "DEFENSIVE" },
      isLoading: false,
      error: null,
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<AdaptiveRiskState />);
    expect(screen.getByTestId("risk-state-active-badge")).toHaveTextContent("ACTIVE");
    // Defensive description should be visible
    expect(
      screen.getByText("Minimal exposure, exit-only mode"),
    ).toBeInTheDocument();
  });

  it("renders with RELAXED state active", () => {
    mockHook.mockReturnValue({
      data: { risk_state: "RELAXED" },
      isLoading: false,
      error: null,
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<AdaptiveRiskState />);
    expect(
      screen.getByText("Full position sizing, all strategies active"),
    ).toBeInTheDocument();
  });

  it("defaults to NORMAL when no data", () => {
    mockHook.mockReturnValue({
      data: {},
      isLoading: false,
      error: null,
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<AdaptiveRiskState />);
    expect(screen.getByTestId("risk-state-active-badge")).toHaveTextContent("ACTIVE");
    expect(screen.getByText("Standard risk limits, normal operations")).toBeInTheDocument();
  });

  it("renders error state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("fail"),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<AdaptiveRiskState />);
    expect(screen.getByTestId("adaptive-risk-error")).toBeInTheDocument();
  });

  it("shows descriptions for all states", () => {
    mockHook.mockReturnValue({
      data: { risk_state: "CAUTIOUS" },
      isLoading: false,
      error: null,
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<AdaptiveRiskState />);
    expect(screen.getByText("Relaxed")).toBeInTheDocument();
    expect(screen.getByText("Normal")).toBeInTheDocument();
    expect(screen.getByText("Cautious")).toBeInTheDocument();
    expect(screen.getByText("Defensive")).toBeInTheDocument();
  });
});
