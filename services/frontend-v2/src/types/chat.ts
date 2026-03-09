export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  tool_calls?: ToolCall[];
  pending_tool?: PendingTool;
  timestamp: string;
}

export interface ToolCall {
  tool_name: string;
  args: Record<string, unknown>;
  result?: string;
  status: "completed" | "failed";
}

export interface PendingTool {
  tool_name: string;
  tier: "T0" | "T1" | "T2" | "T3";
  args: Record<string, unknown>;
  description: string;
  requires_pin: boolean;
}

export interface ChatRequest {
  message: string;
  conversation_id?: string;
}

export interface ChatResponse {
  conversation_id: string;
  message: ChatMessage;
}
