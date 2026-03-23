import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { DailyLossProgress } from "../DailyLossProgress";

vi.mock("@/hooks/queries/useRisk", () => ({
  useRiskMetrics: vi.fn(),
}));

import { useRiskMetrics } from "@/hooks/queries/useRisk";
const mockHook = vi.mocked(useRiskMetrics);

beforeEach(() => {
  vi.clearAllMocks();
});

describe("DailyLossProgress", () => {
  it("renders loading state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<DailyLossProgress />);
    expect(screen.getByTestId("daily-loss-loading")).toBeInTheDocument();
  });

  it("renders with loss data showing SAFE status", () => {
    mockHook.mockReturnValue({
      data: { daily_pnl: -1000, daily_loss_limit: 5000 },
      isLoading: false,
      error: null,
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<DailyLossProgress />);
    expect(screen.getByTestId("daily-loss-progress")).toBeInTheDocument();
    expect(screen.getByTestId("daily-loss-status")).toHaveTextContent("SAFE");
    expect(screen.getByTestId("daily-loss-pct")).toHaveTextContent("20.0%");
  });

  it("renders WARNING status when loss is 50-80% of limit", () => {
    mockHook.mockReturnValue({
      data: { daily_pnl: -3000, daily_loss_limit: 5000 },
      isLoading: false,
      error: null,
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<DailyLossProgress />);
    expect(screen.getByTestId("daily-loss-status")).toHaveTextContent("WARNING");
    expect(screen.getByTestId("daily-loss-pct")).toHaveTextContent("60.0%");
  });

  it("renders CRITICAL status when loss exceeds 80% of limit", () => {
    mockHook.mockReturnValue({
      data: { daily_pnl: -4500, daily_loss_limit: 5000 },
      isLoading: false,
      error: null,
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<DailyLossProgress />);
    expect(screen.getByTestId("daily-loss-status")).toHaveTextContent("CRITICAL");
    expect(screen.getByTestId("daily-loss-pct")).toHaveTextContent("90.0%");
  });

  it("renders with positive P&L showing 0% loss", () => {
    mockHook.mockReturnValue({
      data: { daily_pnl: 2000, daily_loss_limit: 5000 },
      isLoading: false,
      error: null,
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<DailyLossProgress />);
    expect(screen.getByTestId("daily-loss-pct")).toHaveTextContent("0.0%");
    expect(screen.getByTestId("daily-loss-status")).toHaveTextContent("SAFE");
  });

  it("renders error state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("fail"),
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<DailyLossProgress />);
    expect(screen.getByTestId("daily-loss-error")).toBeInTheDocument();
  });

  it("renders progress bar with correct ARIA attributes", () => {
    mockHook.mockReturnValue({
      data: { daily_pnl: -2500, daily_loss_limit: 5000 },
      isLoading: false,
      error: null,
    } as unknown as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<DailyLossProgress />);
    const bar = screen.getByRole("progressbar");
    expect(bar).toHaveAttribute("aria-valuenow", "50");
    expect(bar).toHaveAttribute("aria-valuemin", "0");
    expect(bar).toHaveAttribute("aria-valuemax", "100");
  });
});
