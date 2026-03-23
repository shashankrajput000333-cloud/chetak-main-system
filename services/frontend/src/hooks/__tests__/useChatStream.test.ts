import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, act, waitFor } from "@testing-library/react";
import { useChatStream } from "../useChatStream";
import { useChatStore } from "@/stores/chat.store";

// Mock the API client
vi.mock("@/api/client", () => ({
  default: {
    post: vi.fn(),
    get: vi.fn(),
  },
}));

import api from "@/api/client";
const mockPost = api.post as ReturnType<typeof vi.fn>;

describe("useChatStream", () => {
  beforeEach(() => {
    useChatStore.setState({
      messages: [],
      conversationId: null,
      isLoading: false,
      pendingConfirmation: null,
      error: null,
    });
    vi.clearAllMocks();
  });

  it("returns initial state", () => {
    const { result } = renderHook(() => useChatStream());
    expect(result.current.messages).toEqual([]);
    expect(result.current.isLoading).toBe(false);
    expect(result.current.conversationId).toBeNull();
    expect(result.current.pendingConfirmation).toBeNull();
    expect(result.current.error).toBeNull();
  });

  it("sendMessage adds user message and calls API", async () => {
    mockPost.mockResolvedValueOnce({
      data: {
        conversation_id: "conv-1",
        message: {
          id: "msg_abc",
          role: "assistant",
          parts: [{ type: "text", text: "Here is your summary." }],
          timestamp: "2026-03-24T10:30:00",
        },
      },
    });

    const { result } = renderHook(() => useChatStream());

    await act(async () => {
      await result.current.sendMessage("Show P&L");
    });

    // Should have user message + assistant message
    expect(result.current.messages).toHaveLength(2);
    expect(result.current.messages[0].role).toBe("user");
    expect(result.current.messages[0].parts[0]).toEqual({
      type: "text",
      text: "Show P&L",
    });
    expect(result.current.messages[1].role).toBe("assistant");
    expect(result.current.conversationId).toBe("conv-1");
  });

  it("does not send empty messages", async () => {
    const { result } = renderHook(() => useChatStream());

    await act(async () => {
      await result.current.sendMessage("   ");
    });

    expect(mockPost).not.toHaveBeenCalled();
    expect(result.current.messages).toHaveLength(0);
  });

  it("sets error on API failure", async () => {
    mockPost.mockRejectedValueOnce(new Error("Network error"));

    const { result } = renderHook(() => useChatStream());

    await act(async () => {
      await result.current.sendMessage("hello");
    });

    expect(result.current.error).toBe("Network error");
    // User message should still be there
    expect(result.current.messages).toHaveLength(1);
    expect(result.current.messages[0].role).toBe("user");
  });

  it("detects T1 pending confirmation from response", async () => {
    mockPost.mockResolvedValueOnce({
      data: {
        conversation_id: "conv-2",
        message: {
          id: "msg_def",
          role: "assistant",
          parts: [
            { type: "text", text: "I'll enable strategy ema_crossover." },
            {
              type: "tool_call",
              tool_name: "enable_strategy",
              tool_id: "tc_xyz",
              args: { id: "ema_crossover" },
              tier: "T1",
            },
          ],
          timestamp: "2026-03-24T10:30:00",
        },
      },
    });

    const { result } = renderHook(() => useChatStream());

    await act(async () => {
      await result.current.sendMessage("enable ema_crossover strategy");
    });

    expect(result.current.pendingConfirmation).not.toBeNull();
    expect(result.current.pendingConfirmation?.toolName).toBe(
      "enable_strategy",
    );
    expect(result.current.pendingConfirmation?.tier).toBe("T1");
    expect(result.current.pendingConfirmation?.conversationId).toBe("conv-2");
  });

  it("does NOT set pending confirmation for T0 tools", async () => {
    mockPost.mockResolvedValueOnce({
      data: {
        conversation_id: "conv-3",
        message: {
          id: "msg_ghi",
          role: "assistant",
          parts: [
            {
              type: "tool_call",
              tool_name: "get_dashboard_summary",
              tool_id: "tc_123",
              args: {},
              tier: "T0",
            },
            {
              type: "tool_result",
              tool_id: "tc_123",
              result: { net_pnl: 200 },
              status: "success",
            },
            { type: "text", text: "P&L is +200." },
          ],
          timestamp: "2026-03-24T10:30:00",
        },
      },
    });

    const { result } = renderHook(() => useChatStream());

    await act(async () => {
      await result.current.sendMessage("show pnl");
    });

    expect(result.current.pendingConfirmation).toBeNull();
  });

  it("confirmAction calls confirm endpoint and adds result message", async () => {
    // First, set up a pending confirmation
    useChatStore.setState({
      conversationId: "conv-4",
      pendingConfirmation: {
        conversationId: "conv-4",
        toolId: "tc_001",
        toolName: "place_order",
        tier: "T2",
        description: "Place order",
        args: { symbol: "RELIANCE" },
      },
    });

    mockPost.mockResolvedValueOnce({
      data: {
        success: true,
        result: { message: "Order placed." },
      },
    });

    const { result } = renderHook(() => useChatStream());

    await act(async () => {
      await result.current.confirmAction("1234");
    });

    expect(mockPost).toHaveBeenCalledWith("/chat/confirm/conv-4", {
      tool_id: "tc_001",
      pin: "1234",
    });

    // Should have cleared pending confirmation
    expect(result.current.pendingConfirmation).toBeNull();
    // Should have added a result message
    expect(result.current.messages.length).toBeGreaterThanOrEqual(1);
  });

  it("rejectAction calls reject endpoint and clears confirmation", async () => {
    useChatStore.setState({
      conversationId: "conv-5",
      pendingConfirmation: {
        conversationId: "conv-5",
        toolId: "tc_002",
        toolName: "enable_strategy",
        tier: "T1",
        description: "Enable strategy",
        args: {},
      },
    });

    mockPost.mockResolvedValueOnce({
      data: { success: true },
    });

    const { result } = renderHook(() => useChatStream());

    await act(async () => {
      await result.current.rejectAction();
    });

    expect(mockPost).toHaveBeenCalledWith("/chat/reject/conv-5", {
      tool_id: "tc_002",
    });

    expect(result.current.pendingConfirmation).toBeNull();
    // Should have added a cancel message
    const lastMsg = result.current.messages[result.current.messages.length - 1];
    expect(lastMsg?.parts[0]).toEqual({
      type: "text",
      text: "Action cancelled.",
    });
  });

  it("sends conversation_id on subsequent messages", async () => {
    mockPost.mockResolvedValueOnce({
      data: {
        conversation_id: "conv-6",
        message: {
          id: "msg_1",
          role: "assistant",
          parts: [{ type: "text", text: "Hi" }],
          timestamp: "2026-03-24T10:30:00",
        },
      },
    });

    const { result } = renderHook(() => useChatStream());

    await act(async () => {
      await result.current.sendMessage("hello");
    });

    expect(result.current.conversationId).toBe("conv-6");

    // Second message should include conversation_id
    mockPost.mockResolvedValueOnce({
      data: {
        conversation_id: "conv-6",
        message: {
          id: "msg_2",
          role: "assistant",
          parts: [{ type: "text", text: "Sure" }],
          timestamp: "2026-03-24T10:30:01",
        },
      },
    });

    await act(async () => {
      await result.current.sendMessage("show positions");
    });

    expect(mockPost).toHaveBeenLastCalledWith("/chat/message", {
      message: "show positions",
      conversation_id: "conv-6",
    });
  });

  it("sets isLoading during API call", async () => {
    let resolvePromise: (value: unknown) => void;
    const promise = new Promise((resolve) => {
      resolvePromise = resolve;
    });
    mockPost.mockReturnValueOnce(promise);

    const { result } = renderHook(() => useChatStream());

    // Start sending (don't await)
    act(() => {
      result.current.sendMessage("test");
    });

    // Should be loading
    await waitFor(() => {
      expect(result.current.isLoading).toBe(true);
    });

    // Resolve the API call
    await act(async () => {
      resolvePromise!({
        data: {
          conversation_id: "conv-7",
          message: {
            id: "msg_x",
            role: "assistant",
            parts: [{ type: "text", text: "Done" }],
            timestamp: "2026-03-24T10:30:00",
          },
        },
      });
    });

    expect(result.current.isLoading).toBe(false);
  });
});
