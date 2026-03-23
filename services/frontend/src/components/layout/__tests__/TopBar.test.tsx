import { describe, it, expect } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { TopBar } from "../TopBar";
import { useUIStore } from "@/stores/ui.store";

function renderTopBar() {
  return render(
    <MemoryRouter>
      <TopBar />
    </MemoryRouter>
  );
}

describe("TopBar", () => {
  it("renders the topbar", () => {
    renderTopBar();
    expect(screen.getByTestId("topbar")).toBeInTheDocument();
  });

  it("displays market session badge", () => {
    renderTopBar();
    // Should display one of the session labels
    const topbar = screen.getByTestId("topbar");
    expect(topbar.textContent).toMatch(/Market|Pre-Market|Post-Market/);
  });

  it("displays engine status badge", () => {
    renderTopBar();
    expect(screen.getByText(/Engine:/)).toBeInTheDocument();
  });

  it("displays regime badge", () => {
    renderTopBar();
    expect(screen.getByText(/Regime:/)).toBeInTheDocument();
  });

  it("has chat toggle button", () => {
    renderTopBar();
    expect(screen.getByTestId("chat-toggle")).toBeInTheDocument();
  });

  it("toggles chat panel on click", () => {
    // Reset store state
    useUIStore.setState({ chatPanelOpen: false });
    renderTopBar();
    const btn = screen.getByTestId("chat-toggle");
    fireEvent.click(btn);
    expect(useUIStore.getState().chatPanelOpen).toBe(true);
  });
});
