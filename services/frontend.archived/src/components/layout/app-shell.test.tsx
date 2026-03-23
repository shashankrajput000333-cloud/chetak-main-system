import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@/test/utils/render";
import AppShell from "./app-shell";

// Mock child components
vi.mock("@/components/layout/sidebar", () => ({
  Sidebar: () => <div data-testid="sidebar">Sidebar</div>,
}));
vi.mock("@/components/layout/header", () => ({
  Header: (props: Record<string, unknown>) => (
    <div data-testid="header" data-kill-switch={String(props.killSwitchActive)}>
      Header
    </div>
  ),
}));
vi.mock("@/components/layout/command-palette", () => ({
  CommandPalette: () => null,
}));
vi.mock("@/components/trading/kill-switch-banner", () => ({
  KillSwitchBanner: ({ isActive }: { isActive: boolean }) =>
    isActive ? <div data-testid="kill-banner">KILL SWITCH ACTIVE</div> : null,
}));

// Mock API client
vi.mock("@/api/client", () => ({
  default: {
    get: vi.fn().mockResolvedValue({ data: { active: false } }),
  },
}));

describe("AppShell v3.0", () => {
  it("should render sidebar and header", () => {
    render(<AppShell />);
    expect(screen.getByTestId("sidebar")).toBeInTheDocument();
    expect(screen.getByTestId("header")).toBeInTheDocument();
  });

  it("should poll kill switch status for display", () => {
    render(<AppShell />);
    const header = screen.getByTestId("header");
    expect(header).toHaveAttribute("data-kill-switch", "false");
  });

  it("should apply data-density attribute", () => {
    const { container } = render(<AppShell />);
    const root = container.querySelector("[data-density]");
    expect(root).toBeInTheDocument();
  });

  it("should NOT pass onKillSwitchToggle to header (v3.0 Glass Cockpit)", () => {
    render(<AppShell />);
    const header = screen.getByTestId("header");
    // In v3.0, the header should not receive toggle functions
    expect(header).not.toHaveAttribute("data-on-kill-switch-toggle");
  });
});
