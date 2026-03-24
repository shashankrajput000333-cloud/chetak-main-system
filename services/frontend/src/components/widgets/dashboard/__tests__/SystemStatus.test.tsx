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
        overall: "healthy",
        database: { connected: true, pool_size: 10, pool_free: 5 },
        redis: { connected: true, used_memory_mb: 24 },
        kafka: { connected: true },
        celery: { workers: 3, active_tasks: 1, queued_tasks: 0 },
      },
      isLoading: false,
      error: null,
    } as ReturnType<typeof useSystemHealth>);
    mockRisk.mockReturnValue({
      data: { regime: "TRENDING" },
      isLoading: false,
      error: null,
    } as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<SystemStatus />);
    expect(screen.getByTestId("system-status")).toBeInTheDocument();
    expect(screen.getByText("HEALTHY")).toBeInTheDocument();
    expect(screen.getByText("TRENDING")).toBeInTheDocument();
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

  it("shows degraded state when database down", () => {
    mockHealth.mockReturnValue({
      data: {
        overall: "degraded",
        database: { connected: false },
        redis: { connected: true, used_memory_mb: 10 },
        kafka: { connected: true },
        celery: { workers: 0 },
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
    expect(screen.getByText("DEGRADED")).toBeInTheDocument();
    expect(screen.getByText("Down")).toBeInTheDocument();
  });

  it("shows regime from risk data", () => {
    mockHealth.mockReturnValue({
      data: {
        overall: "healthy",
        database: { connected: true, pool_size: 5 },
        redis: { connected: true, used_memory_mb: 12 },
        kafka: { connected: true },
        celery: { workers: 2 },
      },
      isLoading: false,
      error: null,
    } as ReturnType<typeof useSystemHealth>);
    mockRisk.mockReturnValue({
      data: { regime: "VOLATILE", kill_switch_active: true },
      isLoading: false,
      error: null,
    } as ReturnType<typeof useRiskMetrics>);

    renderWithProviders(<SystemStatus />);
    expect(screen.getByText("VOLATILE")).toBeInTheDocument();
    expect(screen.getByText("ACTIVE")).toBeInTheDocument();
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
