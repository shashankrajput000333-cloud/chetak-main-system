import { describe, it, expect, beforeEach } from "vitest";
import { useChatStore, type ChatMessage } from "../chat.store";

function makeMsg(overrides: Partial<ChatMessage> = {}): ChatMessage {
  return {
    id: `msg_${Date.now()}`,
    role: "assistant",
    parts: [{ type: "text", text: "Hello" }],
    timestamp: new Date().toISOString(),
    ...overrides,
  };
}

describe("chat.store", () => {
  beforeEach(() => {
    useChatStore.setState({
      messages: [],
      conversationId: null,
      isLoading: false,
      pendingConfirmation: null,
      error: null,
    });
  });

  it("starts with empty state", () => {
    const state = useChatStore.getState();
    expect(state.messages).toEqual([]);
    expect(state.conversationId).toBeNull();
    expect(state.isLoading).toBe(false);
    expect(state.pendingConfirmation).toBeNull();
    expect(state.error).toBeNull();
  });

  it("addMessage appends to messages array", () => {
    const msg = makeMsg({ id: "msg_1" });
    useChatStore.getState().addMessage(msg);
    expect(useChatStore.getState().messages).toHaveLength(1);
    expect(useChatStore.getState().messages[0].id).toBe("msg_1");
  });

  it("addMessage clears error", () => {
    useChatStore.setState({ error: "some error" });
    useChatStore.getState().addMessage(makeMsg());
    expect(useChatStore.getState().error).toBeNull();
  });

  it("setConversationId stores the conversation ID", () => {
    useChatStore.getState().setConversationId("conv-123");
    expect(useChatStore.getState().conversationId).toBe("conv-123");
  });

  it("setLoading toggles loading state", () => {
    useChatStore.getState().setLoading(true);
    expect(useChatStore.getState().isLoading).toBe(true);
    useChatStore.getState().setLoading(false);
    expect(useChatStore.getState().isLoading).toBe(false);
  });

  it("setPendingConfirmation sets and clears", () => {
    const req = {
      conversationId: "conv-1",
      toolId: "tc_abc",
      toolName: "enable_strategy",
      tier: "T1" as const,
      description: "Enable ema_crossover",
      args: { id: "ema_crossover" },
    };
    useChatStore.getState().setPendingConfirmation(req);
    expect(useChatStore.getState().pendingConfirmation).toEqual(req);

    useChatStore.getState().setPendingConfirmation(null);
    expect(useChatStore.getState().pendingConfirmation).toBeNull();
  });

  it("setError sets error message", () => {
    useChatStore.getState().setError("network error");
    expect(useChatStore.getState().error).toBe("network error");
  });

  it("clearMessages resets all state", () => {
    useChatStore.getState().addMessage(makeMsg());
    useChatStore.getState().setConversationId("conv-1");
    useChatStore.getState().setLoading(true);
    useChatStore.getState().setError("err");

    useChatStore.getState().clearMessages();

    const state = useChatStore.getState();
    expect(state.messages).toEqual([]);
    expect(state.conversationId).toBeNull();
    expect(state.pendingConfirmation).toBeNull();
    expect(state.error).toBeNull();
  });

  it("preserves message order", () => {
    useChatStore.getState().addMessage(makeMsg({ id: "1" }));
    useChatStore.getState().addMessage(makeMsg({ id: "2" }));
    useChatStore.getState().addMessage(makeMsg({ id: "3" }));
    const ids = useChatStore.getState().messages.map((m) => m.id);
    expect(ids).toEqual(["1", "2", "3"]);
  });

  it("stores user and assistant messages", () => {
    useChatStore.getState().addMessage(makeMsg({ id: "u1", role: "user" }));
    useChatStore.getState().addMessage(makeMsg({ id: "a1", role: "assistant" }));
    const roles = useChatStore.getState().messages.map((m) => m.role);
    expect(roles).toEqual(["user", "assistant"]);
  });
});
