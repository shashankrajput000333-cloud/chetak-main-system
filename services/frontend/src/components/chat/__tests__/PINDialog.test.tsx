import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { PINDialog } from "../PINDialog";
import type { ConfirmationRequest } from "@/stores/chat.store";

const t2Confirmation: ConfirmationRequest = {
  conversationId: "conv-1",
  toolId: "tc_abc",
  toolName: "place_order",
  tier: "T2",
  description: "Place a BUY order: 10 RELIANCE at MARKET",
  args: { symbol: "RELIANCE", side: "BUY", quantity: 10 },
};

const t1Confirmation: ConfirmationRequest = {
  conversationId: "conv-1",
  toolId: "tc_def",
  toolName: "enable_strategy",
  tier: "T1",
  description: "Enable strategy ema_crossover",
  args: { id: "ema_crossover" },
};

const t3Confirmation: ConfirmationRequest = {
  conversationId: "conv-1",
  toolId: "tc_ghi",
  toolName: "activate_kill_switch",
  tier: "T3",
  description: "Activate emergency kill switch",
  args: { reason: "User request" },
};

describe("PINDialog", () => {
  let onConfirm: ReturnType<typeof vi.fn>;
  let onReject: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    onConfirm = vi.fn();
    onReject = vi.fn();
  });

  it("does not render when confirmation is null", () => {
    render(
      <PINDialog
        confirmation={null}
        onConfirm={onConfirm}
        onReject={onReject}
      />,
    );
    expect(screen.queryByTestId("pin-dialog")).not.toBeInTheDocument();
  });

  it("renders dialog when T2 confirmation is provided", () => {
    render(
      <PINDialog
        confirmation={t2Confirmation}
        onConfirm={onConfirm}
        onReject={onReject}
      />,
    );
    expect(screen.getByTestId("pin-dialog")).toBeInTheDocument();
    expect(screen.getByText("Confirm Action")).toBeInTheDocument();
  });

  it("displays the action description", () => {
    render(
      <PINDialog
        confirmation={t2Confirmation}
        onConfirm={onConfirm}
        onReject={onReject}
      />,
    );
    expect(
      screen.getByText("Place a BUY order: 10 RELIANCE at MARKET"),
    ).toBeInTheDocument();
  });

  it("shows tier badge for T2", () => {
    render(
      <PINDialog
        confirmation={t2Confirmation}
        onConfirm={onConfirm}
        onReject={onReject}
      />,
    );
    expect(screen.getByText("T2")).toBeInTheDocument();
  });

  it("shows tier badge for T3", () => {
    render(
      <PINDialog
        confirmation={t3Confirmation}
        onConfirm={onConfirm}
        onReject={onReject}
      />,
    );
    expect(screen.getByText("T3")).toBeInTheDocument();
  });

  it("shows PIN input for T2 confirmation", () => {
    render(
      <PINDialog
        confirmation={t2Confirmation}
        onConfirm={onConfirm}
        onReject={onReject}
      />,
    );
    expect(screen.getByTestId("pin-input")).toBeInTheDocument();
    expect(screen.getByText("Enter 4-digit trading PIN")).toBeInTheDocument();
  });

  it("masks PIN input", () => {
    render(
      <PINDialog
        confirmation={t2Confirmation}
        onConfirm={onConfirm}
        onReject={onReject}
      />,
    );
    const input = screen.getByTestId("pin-input");
    expect(input).toHaveAttribute("type", "password");
  });

  it("limits PIN to 4 numeric digits", async () => {
    const user = userEvent.setup();
    render(
      <PINDialog
        confirmation={t2Confirmation}
        onConfirm={onConfirm}
        onReject={onReject}
      />,
    );
    const input = screen.getByTestId("pin-input") as HTMLInputElement;
    await user.type(input, "12345abc");
    // Should only have 4 digits, no letters
    expect(input.value).toBe("1234");
  });

  it("calls onConfirm with PIN when confirm button clicked", async () => {
    const user = userEvent.setup();
    render(
      <PINDialog
        confirmation={t2Confirmation}
        onConfirm={onConfirm}
        onReject={onReject}
      />,
    );
    const input = screen.getByTestId("pin-input");
    await user.type(input, "1234");

    const confirmBtn = screen.getByTestId("pin-confirm-btn");
    await user.click(confirmBtn);

    expect(onConfirm).toHaveBeenCalledWith("1234");
  });

  it("shows error when PIN is too short", async () => {
    const user = userEvent.setup();
    render(
      <PINDialog
        confirmation={t2Confirmation}
        onConfirm={onConfirm}
        onReject={onReject}
      />,
    );
    const input = screen.getByTestId("pin-input");
    await user.type(input, "12");

    const confirmBtn = screen.getByTestId("pin-confirm-btn");
    // Button should be disabled with only 2 digits
    expect(confirmBtn).toBeDisabled();
  });

  it("calls onReject when cancel button clicked", async () => {
    const user = userEvent.setup();
    render(
      <PINDialog
        confirmation={t2Confirmation}
        onConfirm={onConfirm}
        onReject={onReject}
      />,
    );
    const cancelBtn = screen.getByTestId("pin-cancel-btn");
    await user.click(cancelBtn);

    expect(onReject).toHaveBeenCalledTimes(1);
  });

  it("displays external error from props", () => {
    render(
      <PINDialog
        confirmation={t2Confirmation}
        onConfirm={onConfirm}
        onReject={onReject}
        error="Invalid trading PIN"
      />,
    );
    expect(screen.getByTestId("pin-error")).toBeInTheDocument();
    expect(screen.getByText("Invalid trading PIN")).toBeInTheDocument();
  });

  it("confirms on Enter key in PIN input", async () => {
    const user = userEvent.setup();
    render(
      <PINDialog
        confirmation={t2Confirmation}
        onConfirm={onConfirm}
        onReject={onReject}
      />,
    );
    const input = screen.getByTestId("pin-input");
    await user.type(input, "1234");
    fireEvent.keyDown(input, { key: "Enter" });

    expect(onConfirm).toHaveBeenCalledWith("1234");
  });

  it("shows tool name in human-readable form", () => {
    render(
      <PINDialog
        confirmation={t2Confirmation}
        onConfirm={onConfirm}
        onReject={onReject}
      />,
    );
    expect(screen.getByText("place order")).toBeInTheDocument();
  });
});
