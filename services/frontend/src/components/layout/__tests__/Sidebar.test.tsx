import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Sidebar } from "../Sidebar";

// Mock emergency controls to isolate sidebar nav testing
vi.mock("@/components/controls/KillSwitch", () => ({
  KillSwitch: () => <div data-testid="kill-switch-btn">KS</div>,
}));

vi.mock("@/components/controls/HaltAll", () => ({
  HaltAll: () => <div data-testid="halt-all-btn">HA</div>,
}));

function renderSidebar(initialEntry = "/") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Sidebar />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Sidebar", () => {
  it("renders the sidebar container", () => {
    renderSidebar();
    expect(screen.getByTestId("sidebar")).toBeInTheDocument();
  });

  it("renders all 13 navigation buttons", () => {
    renderSidebar();
    const navIds = [
      "dashboard", "strategies", "pipeline", "risk", "analytics",
      "ml", "simulation", "backoffice", "brokers", "builder",
      "chat", "settings", "activity",
    ];
    for (const id of navIds) {
      expect(screen.getByTestId(`nav-${id}`)).toBeInTheDocument();
    }
  });

  it("highlights the active page (Dashboard at /)", () => {
    renderSidebar("/");
    const dashBtn = screen.getByTestId("nav-dashboard");
    expect(dashBtn.className).toContain("primary");
  });

  it("highlights the Strategies nav when at /strategies", () => {
    renderSidebar("/strategies");
    const stratBtn = screen.getByTestId("nav-strategies");
    expect(stratBtn.className).toContain("primary");
  });

  it("renders kill switch button", () => {
    renderSidebar();
    expect(screen.getByTestId("kill-switch-btn")).toBeInTheDocument();
  });

  it("renders halt all button", () => {
    renderSidebar();
    expect(screen.getByTestId("halt-all-btn")).toBeInTheDocument();
  });

  it("navigates when a nav button is clicked", () => {
    const { container } = renderSidebar("/");
    const stratBtn = screen.getByTestId("nav-strategies");
    fireEvent.click(stratBtn);
    // After clicking, the strategies button should become active
    expect(stratBtn.className).toContain("primary");
  });
});
