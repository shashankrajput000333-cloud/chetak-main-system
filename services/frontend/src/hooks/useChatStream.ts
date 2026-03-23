import { useCallback } from "react";
import api from "@/api/client";
import {
  useChatStore,
  type ChatMessage,
  type ConfirmationRequest,
  type MessagePart,
  type ToolCallPart,
  type ToolTier,
} from "@/stores/chat.store";

// ── Types matching backend ChatResponse ─────────────────

interface BackendChatMessage {
  id: string;
  role: string;
  parts: Array<Record<string, unknown>>;
  timestamp: string;
}

interface ChatResponse {
  conversation_id: string;
  message: BackendChatMessage;
}

interface ConfirmResponse {
  success: boolean;
  result: Record<string, unknown>;
}

// ── Part parsing ────────────────────────────────────────

function parsePart(raw: Record<string, unknown>): MessagePart {
  const type = raw.type as string;

  if (type === "tool_call") {
    return {
      type: "tool_call",
      tool_name: (raw.tool_name as string) ?? "",
      tool_id: (raw.tool_id as string) ?? "",
      args: (raw.args as Record<string, unknown>) ?? {},
      tier: (raw.tier as ToolTier) ?? "T0",
    };
  }

  if (type === "tool_result") {
    return {
      type: "tool_result",
      tool_id: (raw.tool_id as string) ?? "",
      result: (raw.result as Record<string, unknown>) ?? {},
      status: (raw.status as "success" | "error" | "cancelled") ?? "success",
    };
  }

  // Default: text
  return {
    type: "text",
    text: (raw.text as string) ?? "",
  };
}

function toMessage(backend: BackendChatMessage): ChatMessage {
  return {
    id: backend.id,
    role: backend.role as "user" | "assistant",
    parts: backend.parts.map(parsePart),
    timestamp: backend.timestamp,
  };
}

// ── Confirmation text extraction ────────────────────────

function extractConfirmDescription(msg: ChatMessage): string {
  const textPart = msg.parts.find((p) => p.type === "text");
  if (textPart && textPart.type === "text") {
    return textPart.text;
  }
  return "This action requires confirmation.";
}

// ── Hook ─────────────────────────────────────────────────

export function useChatStream() {
  const messages = useChatStore((s) => s.messages);
  const isLoading = useChatStore((s) => s.isLoading);
  const conversationId = useChatStore((s) => s.conversationId);
  const pendingConfirmation = useChatStore((s) => s.pendingConfirmation);
  const error = useChatStore((s) => s.error);

  const addMessage = useChatStore((s) => s.addMessage);
  const setConversationId = useChatStore((s) => s.setConversationId);
  const setLoading = useChatStore((s) => s.setLoading);
  const setPendingConfirmation = useChatStore((s) => s.setPendingConfirmation);
  const setError = useChatStore((s) => s.setError);

  const sendMessage = useCallback(
    async (text: string) => {
      if (!text.trim() || isLoading) return;

      // Add user message locally
      const userMsg: ChatMessage = {
        id: `user_${Date.now()}`,
        role: "user",
        parts: [{ type: "text", text }],
        timestamp: new Date().toISOString(),
      };
      addMessage(userMsg);
      setLoading(true);
      setError(null);

      try {
        const res = await api.post<ChatResponse>("/chat/message", {
          message: text,
          conversation_id: conversationId,
        });

        const data = res.data;
        setConversationId(data.conversation_id);

        const assistantMsg = toMessage(data.message);
        addMessage(assistantMsg);

        // Check if there is a pending tool_call that needs confirmation (T1-T3)
        const toolCall = assistantMsg.parts.find(
          (p): p is ToolCallPart => p.type === "tool_call",
        );

        if (toolCall && toolCall.tier !== "T0") {
          const confirmation: ConfirmationRequest = {
            conversationId: data.conversation_id,
            toolId: toolCall.tool_id,
            toolName: toolCall.tool_name,
            tier: toolCall.tier,
            description: extractConfirmDescription(assistantMsg),
            args: toolCall.args,
          };
          setPendingConfirmation(confirmation);
        }
      } catch (err: unknown) {
        const message =
          err instanceof Error ? err.message : "Failed to send message";
        setError(message);
      } finally {
        setLoading(false);
      }
    },
    [
      isLoading,
      conversationId,
      addMessage,
      setConversationId,
      setLoading,
      setError,
      setPendingConfirmation,
    ],
  );

  const confirmAction = useCallback(
    async (pin?: string) => {
      if (!pendingConfirmation) return;

      setLoading(true);
      setError(null);

      try {
        const res = await api.post<ConfirmResponse>(
          `/chat/confirm/${pendingConfirmation.conversationId}`,
          {
            tool_id: pendingConfirmation.toolId,
            pin: pin ?? null,
          },
        );

        // Add confirmation result as a message
        const resultMsg: ChatMessage = {
          id: `confirm_${Date.now()}`,
          role: "assistant",
          parts: [
            {
              type: "tool_result",
              tool_id: pendingConfirmation.toolId,
              result: res.data.result ?? {},
              status: res.data.success ? "success" : "error",
            },
            {
              type: "text",
              text: res.data.success
                ? "Action completed successfully."
                : "Action failed. Please try again.",
            },
          ],
          timestamp: new Date().toISOString(),
        };
        addMessage(resultMsg);
        setPendingConfirmation(null);
      } catch (err: unknown) {
        const message =
          err instanceof Error ? err.message : "Confirmation failed";
        setError(message);
      } finally {
        setLoading(false);
      }
    },
    [pendingConfirmation, addMessage, setLoading, setError, setPendingConfirmation],
  );

  const rejectAction = useCallback(async () => {
    if (!pendingConfirmation) return;

    try {
      await api.post(
        `/chat/reject/${pendingConfirmation.conversationId}`,
        { tool_id: pendingConfirmation.toolId },
      );

      const cancelMsg: ChatMessage = {
        id: `reject_${Date.now()}`,
        role: "assistant",
        parts: [
          {
            type: "text",
            text: "Action cancelled.",
          },
        ],
        timestamp: new Date().toISOString(),
      };
      addMessage(cancelMsg);
    } catch {
      // Silently handle — action was already rejected client-side
    } finally {
      setPendingConfirmation(null);
    }
  }, [pendingConfirmation, addMessage, setPendingConfirmation]);

  return {
    messages,
    isLoading,
    conversationId,
    pendingConfirmation,
    error,
    sendMessage,
    confirmAction,
    rejectAction,
  };
}
