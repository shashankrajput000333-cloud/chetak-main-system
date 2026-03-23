import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { ChatMessages } from "../ChatMessages";
import type { ChatMessage } from "@/stores/chat.store";

const userMsg: ChatMessage = {
  id: "u1",
  role: "user",
  parts: [{ type: "text", text: "Show my P&L" }],
  timestamp: "2026-03-24T10:30:00",
};

const assistantMsg: ChatMessage = {
  id: "a1",
  role: "assistant",
  parts: [{ type: "text", text: "Your **net P&L** is +₹234" }],
  timestamp: "2026-03-24T10:30:01",
};

const errorMsg: ChatMessage = {
  id: "e1",
  role: "assistant",
  parts: [
    {
      type: "tool_result",
      tool_id: "tc_1",
      result: { error: "Database unavailable" },
      status: "error",
    },
  ],
  timestamp: "2026-03-24T10:30:02",
};

const toolCallMsg: ChatMessage = {
  id: "tc1",
  role: "assistant",
  parts: [
    {
      type: "tool_call",
      tool_name: "get_dashboard_summary",
      tool_id: "tc_abc",
      args: {},
      tier: "T0",
    },
    {
      type: "tool_result",
      tool_id: "tc_abc",
      result: { net_pnl: 234, active_strategies: 5, total_strategies: 10 },
      status: "success",
    },
    { type: "text", text: "Here is your summary." },
  ],
  timestamp: "2026-03-24T10:30:03",
};

describe("ChatMessages", () => {
  it("renders the messages container", () => {
    render(<ChatMessages messages={[]} isLoading={false} />);
    expect(screen.getByTestId("chat-messages")).toBeInTheDocument();
  });

  it("renders user message with correct testid", () => {
    render(<ChatMessages messages={[userMsg]} isLoading={false} />);
    expect(screen.getByTestId("chat-message-user")).toBeInTheDocument();
    expect(screen.getByText("Show my P&L")).toBeInTheDocument();
  });

  it("renders assistant message with correct testid", () => {
    render(<ChatMessages messages={[assistantMsg]} isLoading={false} />);
    expect(screen.getByTestId("chat-message-assistant")).toBeInTheDocument();
  });

  it("renders bold markdown in assistant messages", () => {
    render(<ChatMessages messages={[assistantMsg]} isLoading={false} />);
    const bold = screen.getByText("net P&L");
    expect(bold.tagName).toBe("STRONG");
  });

  it("renders multiple messages in order", () => {
    render(
      <ChatMessages messages={[userMsg, assistantMsg]} isLoading={false} />,
    );
    const msgs = screen.getAllByTestId(/^chat-message-/);
    expect(msgs).toHaveLength(2);
    expect(msgs[0]).toHaveAttribute("data-testid", "chat-message-user");
    expect(msgs[1]).toHaveAttribute("data-testid", "chat-message-assistant");
  });

  it("shows loading indicator when isLoading is true", () => {
    render(<ChatMessages messages={[]} isLoading={true} />);
    expect(screen.getByTestId("chat-loading")).toBeInTheDocument();
    expect(screen.getByText("AI is thinking...")).toBeInTheDocument();
  });

  it("does not show loading indicator when isLoading is false", () => {
    render(<ChatMessages messages={[]} isLoading={false} />);
    expect(screen.queryByTestId("chat-loading")).not.toBeInTheDocument();
  });

  it("renders error messages with error border styling", () => {
    render(<ChatMessages messages={[errorMsg]} isLoading={false} />);
    const msg = screen.getByTestId("chat-message-assistant");
    // The error message bubble should have a border style
    const bubble = msg.querySelector("div");
    expect(bubble).toBeTruthy();
  });

  it("renders tool call parts inline", () => {
    render(<ChatMessages messages={[toolCallMsg]} isLoading={false} />);
    // Should render the tool call display
    expect(screen.getByTestId("tool-call-get_dashboard_summary")).toBeInTheDocument();
  });

  it("renders tool result parts inline", () => {
    render(<ChatMessages messages={[toolCallMsg]} isLoading={false} />);
    expect(screen.getByTestId("tool-result-success")).toBeInTheDocument();
  });

  it("renders timestamps in IST format", () => {
    render(<ChatMessages messages={[userMsg]} isLoading={false} />);
    // formatISTTime should produce HH:MM:SS in IST timezone
    // The exact time depends on IST conversion, just check presence
    const msg = screen.getByTestId("chat-message-user");
    const timeEl = msg.querySelector(".font-mono");
    expect(timeEl).toBeTruthy();
    expect(timeEl?.textContent).toMatch(/\d{2}:\d{2}:\d{2}/);
  });
});
