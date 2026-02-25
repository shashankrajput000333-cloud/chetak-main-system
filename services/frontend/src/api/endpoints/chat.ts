import api from "@/api/client";

// ── Message types ────────────────────────────────────────────

export type MessageRole = "user" | "assistant" | "system";
export type ToolTier = "T0" | "T1" | "T2" | "T3";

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
  status: "success" | "error" | "pending" | "cancelled";
}

export interface TextPart {
  type: "text";
  text: string;
}

export type MessagePart = TextPart | ToolCallPart | ToolResultPart;

export interface ChatMessage {
  id: string;
  role: MessageRole;
  parts: MessagePart[];
  timestamp: string;
}

export interface ChatRequest {
  message: string;
  conversation_id?: string;
  provider?: "claude" | "gpt4" | "gpt4o-mini";
}

export interface ChatResponse {
  conversation_id: string;
  message: ChatMessage;
}

// ── API functions ────────────────────────────────────────────

export const chatApi = {
  /** Send a message and get a full response (non-streaming) */
  sendMessage: (req: ChatRequest) =>
    api.post<ChatResponse>("/chat/message", req),

  /** Get conversation history */
  getHistory: (conversationId: string) =>
    api.get<{ messages: ChatMessage[] }>(`/chat/history/${conversationId}`),

  /** Confirm a tool action (T1-T3) */
  confirmTool: (conversationId: string, toolId: string, pin?: string) =>
    api.post<{ success: boolean; result: Record<string, unknown> }>(
      `/chat/confirm/${conversationId}`,
      { tool_id: toolId, pin },
    ),

  /** Reject a tool action */
  rejectTool: (conversationId: string, toolId: string) =>
    api.post<{ success: boolean }>(
      `/chat/reject/${conversationId}`,
      { tool_id: toolId },
    ),
};
