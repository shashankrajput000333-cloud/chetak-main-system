/**
 * MSW handlers for chat API endpoints.
 */
import { http, HttpResponse, delay } from "msw";

const API_BASE = "/api/v1";

let conversationIdCounter = 1;

export const chatHandlers = [
  // POST /chat/message
  http.post(`${API_BASE}/chat/message`, async ({ request }) => {
    await delay(50);
    const body = (await request.json()) as {
      message: string;
      conversation_id?: string;
      provider?: string;
    };

    const convId = body.conversation_id || `conv-${conversationIdCounter++}`;
    const msg = body.message.toLowerCase();

    // Simulate intent detection
    if (msg.includes("p&l") || msg.includes("pnl")) {
      return HttpResponse.json({
        conversation_id: convId,
        message: {
          id: `msg_${Date.now()}`,
          role: "assistant",
          parts: [
            {
              type: "tool_call",
              tool_name: "get_dashboard_summary",
              tool_id: "tc_abc123",
              args: {},
              tier: "T0",
            },
            {
              type: "tool_result",
              tool_id: "tc_abc123",
              result: { net_pnl: 45230, realized_pnl: 38500, unrealized_pnl: 6730, positions: 5, orders_filled: 12, win_rate: 67 },
              status: "success",
            },
            { type: "text", text: "Your net P&L today is ₹45,230." },
          ],
          timestamp: new Date().toISOString(),
        },
      });
    }

    if (msg.includes("position")) {
      return HttpResponse.json({
        conversation_id: convId,
        message: {
          id: `msg_${Date.now()}`,
          role: "assistant",
          parts: [
            {
              type: "tool_call",
              tool_name: "get_positions",
              tool_id: "tc_def456",
              args: {},
              tier: "T0",
            },
            {
              type: "tool_result",
              tool_id: "tc_def456",
              result: { positions: [{ symbol: "RELIANCE", qty: 100, entry: 2840, ltp: 2850, pnl: 1000 }] },
              status: "success",
            },
            { type: "text", text: "Here are your open positions:" },
          ],
          timestamp: new Date().toISOString(),
        },
      });
    }

    if (msg.includes("close")) {
      return HttpResponse.json({
        conversation_id: convId,
        message: {
          id: `msg_${Date.now()}`,
          role: "assistant",
          parts: [
            { type: "text", text: "I'll close your TCS position. Please confirm with PIN." },
            {
              type: "tool_call",
              tool_name: "close_position",
              tool_id: "tc_ghi789",
              args: { symbol: "TCS" },
              tier: "T2",
            },
          ],
          timestamp: new Date().toISOString(),
        },
      });
    }

    // Default help response
    return HttpResponse.json({
      conversation_id: convId,
      message: {
        id: `msg_${Date.now()}`,
        role: "assistant",
        parts: [{ type: "text", text: "I can help you with trading queries." }],
        timestamp: new Date().toISOString(),
      },
    });
  }),

  // POST /chat/confirm/:conversationId
  http.post(`${API_BASE}/chat/confirm/:conversationId`, async () => {
    await delay(50);
    return HttpResponse.json({
      success: true,
      result: { message: "Position closed successfully" },
    });
  }),

  // POST /chat/reject/:conversationId
  http.post(`${API_BASE}/chat/reject/:conversationId`, async () => {
    await delay(50);
    return HttpResponse.json({ success: true });
  }),

  // GET /chat/history/:conversationId
  http.get(`${API_BASE}/chat/history/:conversationId`, async () => {
    await delay(50);
    return HttpResponse.json({ messages: [] });
  }),
];

export const resetChatMocks = (): void => {
  conversationIdCounter = 1;
};
