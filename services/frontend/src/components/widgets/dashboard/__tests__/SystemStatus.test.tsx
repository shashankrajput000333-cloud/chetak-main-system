import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { SystemStatus } from "../SystemStatus";

vi.mock("@/hooks/queries/useSystem", () => ({
  useSystemHealth: vi.fn(),
}));

vi.mock("@/hooks/queries/useRisk", () => ({
  useRiskMetrics: vi.fn(),
}));

import { useSystemHealth } from "@/hooks/queries/useSystem";
import { useRiskMetrics } from "@/hooks/queries/useRisk";
const mockHealth = vi.mocked(useSystemHealth);
const mockRisk = vi.mocked(useRiskMetrics);

beforeEach(() => {
  vi.clearAllMocks();
});

describe("SystemStatus", () => {
  it("renders loading state", () => {
    mockHealth.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
    } as ReturnType<typeof useSystemHealth>);
    mockRisk.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
    } as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<SystemStatus />);
    expect(screen.getByTestId("system-status-loading")).toBeInTheDocument();
  });

  it("renders with health data", () => {
    mockHealth.mockReturnValue({
      data: {
        engine: { status: "running" },
        oms: { heartbeat_age_ms: 3000 },
        broker: { connected: true, name: "Fyers" },
        ml: { champion_model: "xgboost_v2", accuracy: 0.72 },
        strategies: { active: 19, total: 23 },
      },
      isLoading: false,
      error: null,
    } as ReturnType<typeof useSystemHealth>);
    mockRisk.mockReturnValue({
      data: {},
      isLoading: false,
      error: null,
    } as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<SystemStatus />);
    expect(screen.getByTestId("system-status")).toBeInTheDocument();
    expect(screen.getByText("RUNNING")).toBeInTheDocument();
    expect(screen.getByText("Connected")).toBeInTheDocument();
    expect(screen.getByText("xgboost_v2")).toBeInTheDocument();
    expect(screen.getByText("72.0%")).toBeInTheDocument();
    expect(screen.getByText("19/23 active")).toBeInTheDocument();
  });

  it("renders error state when both hooks fail", () => {
    mockHealth.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("API error"),
    } as ReturnType<typeof useSystemHealth>);
    mockRisk.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("API error"),
    } as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<SystemStatus />);
    expect(screen.getByTestId("system-status-error")).toBeInTheDocument();
  });

  it("shows disconnected broker", () => {
    mockHealth.mockReturnValue({
      data: {
        engine: { status: "running" },
        oms: { heartbeat_age_ms: 3000 },
        broker: { connected: false, name: "Fyers" },
        strategies: { active: 10, total: 10 },
      },
      isLoading: false,
      error: null,
    } as ReturnType<typeof useSystemHealth>);
    mockRisk.mockReturnValue({
      data: {},
      isLoading: false,
      error: null,
    } as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<SystemStatus />);
    expect(screen.getByText("Disconnected")).toBeInTheDocument();
  });

  it("shows engine status labels", () => {
    mockHealth.mockReturnValue({
      data: {
        engine: { status: "pre_market" },
        oms: { heartbeat_age_ms: 1000 },
        broker: { connected: true, name: "Fyers" },
        strategies: { active: 5, total: 10 },
      },
      isLoading: false,
      error: null,
    } as ReturnType<typeof useSystemHealth>);
    mockRisk.mockReturnValue({
      data: {},
      isLoading: false,
      error: null,
    } as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<SystemStatus />);
    expect(screen.getByText("PRE MARKET")).toBeInTheDocument();
  });

  it("renders with empty data gracefully", () => {
    mockHealth.mockReturnValue({
      data: {},
      isLoading: false,
      error: null,
    } as ReturnType<typeof useSystemHealth>);
    mockRisk.mockReturnValue({
      data: {},
      isLoading: false,
      error: null,
    } as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<SystemStatus />);
    expect(screen.getByTestId("system-status")).toBeInTheDocument();
  });
});
