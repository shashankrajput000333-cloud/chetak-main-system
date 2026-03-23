import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { ToolCallDisplay } from "../ToolCallDisplay";
import type { ToolCallPart, ToolResultPart } from "@/stores/chat.store";

describe("ToolCallDisplay", () => {
  describe("tool_call rendering", () => {
    it("renders T0 tool call with read badge", () => {
      const part: ToolCallPart = {
        type: "tool_call",
        tool_name: "get_dashboard_summary",
        tool_id: "tc_abc",
        args: {},
        tier: "T0",
      };
      render(<ToolCallDisplay part={part} />);
      expect(screen.getByTestId("tool-call-get_dashboard_summary")).toBeInTheDocument();
      expect(screen.getByTestId("tier-badge-T0")).toBeInTheDocument();
      expect(screen.getByText(/Read/)).toBeInTheDocument();
    });

    it("renders T1 tool call with confirm/cancel buttons", () => {
      const onConfirm = vi.fn();
      const onReject = vi.fn();
      const part: ToolCallPart = {
        type: "tool_call",
        tool_name: "enable_strategy",
        tool_id: "tc_def",
        args: { id: "ema_crossover" },
        tier: "T1",
      };
      render(
        <ToolCallDisplay part={part} onConfirm={onConfirm} onReject={onReject} />,
      );
      expect(screen.getByTestId("tool-call-enable_strategy")).toBeInTheDocument();
      expect(screen.getByTestId("tier-badge-T1")).toBeInTheDocument();
      expect(screen.getByText(/Config/)).toBeInTheDocument();
      expect(screen.getByTestId("tool-confirm-btn")).toBeInTheDocument();
      expect(screen.getByTestId("tool-reject-btn")).toBeInTheDocument();
    });

    it("renders T2 tool call with 'Confirm with PIN' button", () => {
      const part: ToolCallPart = {
        type: "tool_call",
        tool_name: "place_order",
        tool_id: "tc_ghi",
        args: { symbol: "RELIANCE", side: "BUY", quantity: 10 },
        tier: "T2",
      };
      render(<ToolCallDisplay part={part} />);
      expect(screen.getByTestId("tier-badge-T2")).toBeInTheDocument();
      expect(screen.getByText(/Financial/)).toBeInTheDocument();
      expect(screen.getByText("Confirm with PIN")).toBeInTheDocument();
    });

    it("renders T3 tool call (emergency)", () => {
      const part: ToolCallPart = {
        type: "tool_call",
        tool_name: "activate_kill_switch",
        tool_id: "tc_jkl",
        args: { reason: "User request" },
        tier: "T3",
      };
      render(<ToolCallDisplay part={part} />);
      expect(screen.getByTestId("tier-badge-T3")).toBeInTheDocument();
      expect(screen.getByText(/Emergency/)).toBeInTheDocument();
    });

    it("T0 does NOT show confirm/cancel buttons", () => {
      const part: ToolCallPart = {
        type: "tool_call",
        tool_name: "get_positions",
        tool_id: "tc_mno",
        args: {},
        tier: "T0",
      };
      render(<ToolCallDisplay part={part} />);
      expect(screen.queryByTestId("tool-confirm-btn")).not.toBeInTheDocument();
      expect(screen.queryByTestId("tool-reject-btn")).not.toBeInTheDocument();
    });

    it("calls onConfirm when confirm button clicked", () => {
      const onConfirm = vi.fn();
      const part: ToolCallPart = {
        type: "tool_call",
        tool_name: "enable_strategy",
        tool_id: "tc_pqr",
        args: {},
        tier: "T1",
      };
      render(<ToolCallDisplay part={part} onConfirm={onConfirm} />);
      fireEvent.click(screen.getByTestId("tool-confirm-btn"));
      expect(onConfirm).toHaveBeenCalledTimes(1);
    });

    it("calls onReject when cancel button clicked", () => {
      const onReject = vi.fn();
      const part: ToolCallPart = {
        type: "tool_call",
        tool_name: "disable_strategy",
        tool_id: "tc_stu",
        args: {},
        tier: "T1",
      };
      render(<ToolCallDisplay part={part} onReject={onReject} />);
      fireEvent.click(screen.getByTestId("tool-reject-btn"));
      expect(onReject).toHaveBeenCalledTimes(1);
    });

    it("displays correct tool display name", () => {
      const part: ToolCallPart = {
        type: "tool_call",
        tool_name: "get_ml_status",
        tool_id: "tc_xyz",
        args: {},
        tier: "T0",
      };
      render(<ToolCallDisplay part={part} />);
      expect(screen.getByText("ML Pipeline Status")).toBeInTheDocument();
    });
  });

  describe("tool_result rendering", () => {
    it("renders success result with check icon", () => {
      const part: ToolResultPart = {
        type: "tool_result",
        tool_id: "tc_abc",
        result: { message: "Strategy enabled." },
        status: "success",
      };
      render(<ToolCallDisplay part={part} />);
      expect(screen.getByTestId("tool-result-success")).toBeInTheDocument();
      expect(screen.getByText("Strategy enabled.")).toBeInTheDocument();
    });

    it("renders error result with X icon and error text", () => {
      const part: ToolResultPart = {
        type: "tool_result",
        tool_id: "tc_def",
        result: { error: "OMS not available" },
        status: "error",
      };
      render(<ToolCallDisplay part={part} />);
      expect(screen.getByTestId("tool-result-error")).toBeInTheDocument();
      expect(screen.getByText("OMS not available")).toBeInTheDocument();
    });

    it("renders cancelled result", () => {
      const part: ToolResultPart = {
        type: "tool_result",
        tool_id: "tc_ghi",
        result: { message: "Action cancelled by user." },
        status: "cancelled",
      };
      render(<ToolCallDisplay part={part} />);
      expect(screen.getByTestId("tool-result-cancelled")).toBeInTheDocument();
    });
  });
});
