import { create } from "zustand";

// ── Types ────────────────────────────────────────────────

export type MessageRole = "user" | "assistant" | "system";

export type ToolTier = "T0" | "T1" | "T2" | "T3";

export interface TextPart {
  type: "text";
  text: string;
}

export interface ToolCallPart {
  type: "tool_call";
  tool_name: string;
  tool_id: string;
  args: Record<string, unknown>;
  tier: ToolTier;
}

export interface ToolResultPart {
  type: "tool_result";
  tool_id: string;
  result: Record<string, unknown>;
  status: "success" | "error" | "cancelled";
}

export type MessagePart = TextPart | ToolCallPart | ToolResultPart;

export interface ChatMessage {
  id: string;
  role: MessageRole;
  parts: MessagePart[];
  timestamp: string;
}

export interface ConfirmationRequest {
  conversationId: string;
  toolId: string;
  toolName: string;
  tier: ToolTier;
  description: string;
  args: Record<string, unknown>;
}

// ── Store ────────────────────────────────────────────────

interface ChatState {
  messages: ChatMessage[];
  conversationId: string | null;
  isLoading: boolean;
  pendingConfirmation: ConfirmationRequest | null;
  error: string | null;

  addMessage: (msg: ChatMessage) => void;
  setConversationId: (id: string) => void;
  setLoading: (loading: boolean) => void;
  setPendingConfirmation: (req: ConfirmationRequest | null) => void;
  setError: (error: string | null) => void;
  clearMessages: () => void;
}

export const useChatStore = create<ChatState>((set) => ({
  messages: [],
  conversationId: null,
  isLoading: false,
  pendingConfirmation: null,
  error: null,

  addMessage: (msg) =>
    set((s) => ({ messages: [...s.messages, msg], error: null })),

  setConversationId: (id) => set({ conversationId: id }),

  setLoading: (loading) => set({ isLoading: loading }),

  setPendingConfirmation: (req) => set({ pendingConfirmation: req }),

  setError: (error) => set({ error }),

  clearMessages: () =>
    set({ messages: [], conversationId: null, pendingConfirmation: null, error: null }),
}));
