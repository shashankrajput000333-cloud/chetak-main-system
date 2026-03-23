import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { TooltipProvider } from "@/components/ui/tooltip";
import { KillSwitch } from "../KillSwitch";

// Mock the API client
vi.mock("@/api/client", () => ({
  default: {
    post: vi.fn().mockResolvedValue({ data: { status: "activated" } }),
  },
}));

function renderKillSwitch() {
  return render(
    <MemoryRouter>
      <TooltipProvider>
        <KillSwitch />
      </TooltipProvider>
    </MemoryRouter>
  );
}

describe("KillSwitch", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders the kill switch button", () => {
    renderKillSwitch();
    expect(screen.getByTestId("kill-switch-btn")).toBeInTheDocument();
  });

  it("opens confirmation dialog on click", () => {
    renderKillSwitch();
    fireEvent.click(screen.getByTestId("kill-switch-btn"));
    expect(screen.getByText("Activate Kill Switch")).toBeInTheDocument();
  });

  it("shows warning description in dialog", () => {
    renderKillSwitch();
    fireEvent.click(screen.getByTestId("kill-switch-btn"));
    expect(screen.getByText(/immediately halt ALL trading/)).toBeInTheDocument();
  });

  it("has confirm and cancel buttons", () => {
    renderKillSwitch();
    fireEvent.click(screen.getByTestId("kill-switch-btn"));
    expect(screen.getByTestId("kill-switch-confirm")).toBeInTheDocument();
    expect(screen.getByText("Cancel")).toBeInTheDocument();
  });

  it("calls API on confirm", async () => {
    const { default: api } = await import("@/api/client");
    renderKillSwitch();
    fireEvent.click(screen.getByTestId("kill-switch-btn"));
    fireEvent.click(screen.getByTestId("kill-switch-confirm"));
    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith("/trading/kill-switch", { action: "activate" });
    });
  });

  it("closes dialog on cancel", () => {
    renderKillSwitch();
    fireEvent.click(screen.getByTestId("kill-switch-btn"));
    expect(screen.getByText("Activate Kill Switch")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Cancel"));
    expect(screen.queryByText("Activate Kill Switch")).not.toBeInTheDocument();
  });
});
