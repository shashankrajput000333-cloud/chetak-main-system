import api from "@/api/client";
import type { ChatRequest, ChatResponse, ChatMessage } from "@/types/chat";

export const chatApi = {
  sendMessage: (data: ChatRequest) =>
    api.post<ChatResponse>("/chat/message", data),
  getHistory: (conversationId: string) =>
    api.get<ChatMessage[]>(`/chat/history/${conversationId}`),
  confirmTool: (conversationId: string, pin?: string) =>
    api.post(`/chat/confirm/${conversationId}`, { pin }),
  rejectTool: (conversationId: string) =>
    api.post(`/chat/reject/${conversationId}`),
};
