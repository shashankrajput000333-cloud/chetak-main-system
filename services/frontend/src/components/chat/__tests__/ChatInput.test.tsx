import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ChatInput } from "../ChatInput";

describe("ChatInput", () => {
  let onSend: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    onSend = vi.fn();
  });

  it("renders textarea and send button", () => {
    render(<ChatInput onSend={onSend} />);
    expect(screen.getByTestId("chat-textarea")).toBeInTheDocument();
    expect(screen.getByTestId("chat-send-btn")).toBeInTheDocument();
  });

  it("shows placeholder text when enabled", () => {
    render(<ChatInput onSend={onSend} />);
    const textarea = screen.getByTestId("chat-textarea");
    expect(textarea).toHaveAttribute(
      "placeholder",
      expect.stringContaining("Ask about your portfolio"),
    );
  });

  it("shows 'AI is thinking...' when disabled", () => {
    render(<ChatInput onSend={onSend} disabled />);
    const textarea = screen.getByTestId("chat-textarea");
    expect(textarea).toHaveAttribute("placeholder", "AI is thinking...");
    expect(textarea).toBeDisabled();
  });

  it("calls onSend with trimmed text when clicking send button", async () => {
    const user = userEvent.setup();
    render(<ChatInput onSend={onSend} />);

    const textarea = screen.getByTestId("chat-textarea");
    await user.type(textarea, "  show positions  ");

    const sendBtn = screen.getByTestId("chat-send-btn");
    await user.click(sendBtn);

    expect(onSend).toHaveBeenCalledWith("show positions");
  });

  it("sends on Enter key (not Shift+Enter)", async () => {
    render(<ChatInput onSend={onSend} />);

    const textarea = screen.getByTestId("chat-textarea");
    fireEvent.change(textarea, { target: { value: "test message" } });
    fireEvent.keyDown(textarea, { key: "Enter", shiftKey: false });

    expect(onSend).toHaveBeenCalledWith("test message");
  });

  it("does NOT send on Shift+Enter (allows newline)", () => {
    render(<ChatInput onSend={onSend} />);

    const textarea = screen.getByTestId("chat-textarea");
    fireEvent.change(textarea, { target: { value: "line 1" } });
    fireEvent.keyDown(textarea, { key: "Enter", shiftKey: true });

    expect(onSend).not.toHaveBeenCalled();
  });

  it("does not send empty messages", () => {
    render(<ChatInput onSend={onSend} />);

    const textarea = screen.getByTestId("chat-textarea");
    fireEvent.change(textarea, { target: { value: "   " } });
    fireEvent.keyDown(textarea, { key: "Enter", shiftKey: false });

    expect(onSend).not.toHaveBeenCalled();
  });

  it("clears input after sending", async () => {
    const user = userEvent.setup();
    render(<ChatInput onSend={onSend} />);

    const textarea = screen.getByTestId("chat-textarea") as HTMLTextAreaElement;
    await user.type(textarea, "hello");
    await user.click(screen.getByTestId("chat-send-btn"));

    expect(textarea.value).toBe("");
  });

  it("disables send button when input is empty", () => {
    render(<ChatInput onSend={onSend} />);
    const sendBtn = screen.getByTestId("chat-send-btn");
    expect(sendBtn).toBeDisabled();
  });

  it("disables send button when disabled prop is true", async () => {
    const user = userEvent.setup();
    render(<ChatInput onSend={onSend} disabled />);

    const textarea = screen.getByTestId("chat-textarea");
    // Cannot type into disabled textarea via userEvent
    expect(textarea).toBeDisabled();

    const sendBtn = screen.getByTestId("chat-send-btn");
    expect(sendBtn).toBeDisabled();
  });
});
