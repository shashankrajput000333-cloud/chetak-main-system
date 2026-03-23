import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { KillSwitchPanel } from "../KillSwitchPanel";

vi.mock("@/hooks/queries/useRisk", () => ({
  useKillSwitchStatus: vi.fn(),
}));

import { useKillSwitchStatus } from "@/hooks/queries/useRisk";
const mockHook = vi.mocked(useKillSwitchStatus);

beforeEach(() => {
  vi.clearAllMocks();
});

describe("KillSwitchPanel", () => {
  it("renders loading state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
    } as unknown as ReturnType<typeof useKillSwitchStatus>);

    renderWithProviders(<KillSwitchPanel />);
    expect(screen.getByTestId("kill-switch-loading")).toBeInTheDocument();
  });

  it("renders INACTIVE status", () => {
    mockHook.mockReturnValue({
      data: { active: false },
      isLoading: false,
      error: null,
    } as unknown as ReturnType<typeof useKillSwitchStatus>);

    renderWithProviders(<KillSwitchPanel />);
    expect(screen.getByTestId("kill-switch-panel")).toBeInTheDocument();
    expect(screen.getByTestId("kill-switch-status")).toHaveTextContent(
      "KILL SWITCH INACTIVE",
    );
  });

  it("renders ACTIVE status with reason", () => {
    mockHook.mockReturnValue({
      data: {
        active: true,
        last_triggered: "2026-03-24T10:00:00Z",
        reason: "Daily loss limit breached",
        triggered_by: "OMS",
      },
      isLoading: false,
      error: null,
    } as unknown as ReturnType<typeof useKillSwitchStatus>);

    renderWithProviders(<KillSwitchPanel />);
    expect(screen.getByTestId("kill-switch-status")).toHaveTextContent(
      "KILL SWITCH ACTIVE",
    );
    expect(screen.getByTestId("kill-switch-reason")).toHaveTextContent(
      "Daily loss limit breached",
    );
  });

  it("renders trigger history", () => {
    mockHook.mockReturnValue({
      data: {
        active: false,
        history: [
          {
            timestamp: "2026-03-24T10:00:00Z",
            reason: "Manual halt",
            action: "activated",
          },
          {
            timestamp: "2026-03-24T10:05:00Z",
            reason: "Manual resume",
            action: "deactivated",
          },
        ],
      },
      isLoading: false,
      error: null,
    } as unknown as ReturnType<typeof useKillSwitchStatus>);

    renderWithProviders(<KillSwitchPanel />);
    expect(screen.getByText("Recent History")).toBeInTheDocument();
    expect(screen.getByText("Manual halt")).toBeInTheDocument();
    expect(screen.getByText("Manual resume")).toBeInTheDocument();
  });

  it("renders empty state when no events", () => {
    mockHook.mockReturnValue({
      data: { active: false },
      isLoading: false,
      error: null,
    } as unknown as ReturnType<typeof useKillSwitchStatus>);

    renderWithProviders(<KillSwitchPanel />);
    expect(
      screen.getByText("No kill switch events recorded"),
    ).toBeInTheDocument();
  });

  it("renders error state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("fail"),
    } as unknown as ReturnType<typeof useKillSwitchStatus>);

    renderWithProviders(<KillSwitchPanel />);
    expect(screen.getByTestId("kill-switch-error")).toBeInTheDocument();
  });
});
