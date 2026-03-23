import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { TooltipProvider } from "@/components/ui/tooltip";
import { HaltAll } from "../HaltAll";

// Mock the API client
vi.mock("@/api/client", () => ({
  default: {
    post: vi.fn().mockResolvedValue({ data: { status: "halted" } }),
  },
}));

function renderHaltAll() {
  return render(
    <MemoryRouter>
      <TooltipProvider>
        <HaltAll />
      </TooltipProvider>
    </MemoryRouter>
  );
}

describe("HaltAll", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders the halt all button", () => {
    renderHaltAll();
    expect(screen.getByTestId("halt-all-btn")).toBeInTheDocument();
  });

  it("opens confirmation dialog on click", () => {
    renderHaltAll();
    fireEvent.click(screen.getByTestId("halt-all-btn"));
    expect(screen.getByText("Halt All Strategies")).toBeInTheDocument();
  });

  it("shows description in dialog", () => {
    renderHaltAll();
    fireEvent.click(screen.getByTestId("halt-all-btn"));
    expect(screen.getByText(/pause all active strategies/)).toBeInTheDocument();
  });

  it("has confirm and cancel buttons", () => {
    renderHaltAll();
    fireEvent.click(screen.getByTestId("halt-all-btn"));
    expect(screen.getByTestId("halt-all-confirm")).toBeInTheDocument();
    expect(screen.getByText("Cancel")).toBeInTheDocument();
  });

  it("calls API on confirm", async () => {
    const { default: api } = await import("@/api/client");
    renderHaltAll();
    fireEvent.click(screen.getByTestId("halt-all-btn"));
    fireEvent.click(screen.getByTestId("halt-all-confirm"));
    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith("/strategies/halt-all");
    });
  });

  it("closes dialog on cancel", () => {
    renderHaltAll();
    fireEvent.click(screen.getByTestId("halt-all-btn"));
    expect(screen.getByText("Halt All Strategies")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Cancel"));
    expect(screen.queryByText("Halt All Strategies")).not.toBeInTheDocument();
  });
});
