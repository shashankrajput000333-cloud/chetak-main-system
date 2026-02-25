# AI Chat Architecture

> **Status**: Frontend built + backend wired + Telegram wired | Date: 2026-02-26

## Overview

Claude/GPT-powered conversational trading assistant inside the Chetak platform. The trader types natural language queries ("What's my P&L today?", "Close my TCS position") and the AI responds with data from internal tools, requiring human confirmation for destructive actions.

## Architecture

```
Frontend (React)              Forge (FastAPI)                AI Provider
    |                              |                              |
    |-- POST /api/v1/chat -------> |                              |
    |   (SSE streaming)            |-- anthropic/openai SDK -----> |
    |                              |<-- stream + tool_calls ------ |
    |                              |                              |
    |                              |-- tool: get_positions()      |
    |                              |   (calls internal service)   |
    |                              |-- tool result -> AI          |
    |                              |<-- final stream ------------ |
    |<-- SSE stream -------------- |                              |
```

**Key principle**: The bot does NOT call the AI directly. It goes through forge's `/api/v1/chat` SSE endpoint. This means tool definitions, safety tiers, and audit logging are shared across web and Telegram.

## Tool Safety Tiers

| Tier | Action Type | Examples | Confirmation | Auth |
|------|-------------|----------|-------------|------|
| **T0 Read** | Query data | "What's my P&L?", "Show positions", "ML status" | None | JWT |
| **T1 Soft Write** | Low-risk config | "Enable momentum_rsi", "Update RSI period to 21" | Inline confirm | JWT |
| **T2 Financial** | Order placement | "Buy 100 RELIANCE", "Close TCS position" | PIN challenge | JWT + PIN |
| **T3 Emergency** | System control | "Activate kill switch", "Disable all strategies" | PIN + typed phrase | JWT + PIN + phrase |

### Tool Definitions

**Read tools (T0)** — execute immediately, no confirmation:
- `get_positions()` — current positions with P&L
- `get_orders(status?)` — recent orders
- `get_strategies()` — strategy list with status
- `get_dashboard_summary()` — aggregate metrics
- `get_ml_status()` — ML pipeline health
- `get_kill_switch_status()` — kill switch state
- `search_instruments(query)` — symbol search
- `get_candles(symbol, timeframe)` — OHLCV data

**Action tools (T1-T3)** — return proposal for confirmation:
- `enable_strategy(id)` / `disable_strategy(id)` — T1
- `update_strategy_params(id, params)` — T1
- `place_order(symbol, side, qty, type, price?)` — T2
- `close_position(symbol)` — T2
- `cancel_order(order_id)` — T2
- `activate_kill_switch(reason)` — T3
- `deactivate_kill_switch()` — T3

## Message Format

```typescript
interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "system";
  parts: MessagePart[];        // Multi-part messages (text + tool calls)
  timestamp: string;           // ISO 8601
}

type MessagePart =
  | { type: "text"; text: string }
  | { type: "tool_call"; tool_name: string; tool_id: string; args: Record<string, unknown>; tier: "T0"|"T1"|"T2"|"T3" }
  | { type: "tool_result"; tool_id: string; result: Record<string, unknown>; status: "success"|"error"|"pending"|"cancelled" }
```

## Frontend Implementation

**Current state**: Built with demo mode (simulated responses). Ready for backend wiring.

- `src/pages/chat/ChatPage.tsx` — main page
- `src/api/endpoints/chat.ts` — API client with typed interfaces

**Features**:
- Message bubbles with user/assistant/system roles
- Tool call cards with tier badges and color coding
- Order preview cards (T2+) with PIN confirmation flow
- Inline position tables and dashboard summary cards
- Provider selector (Claude/GPT-4o/GPT-4o-mini) persisted to localStorage
- Suggestion chips for first-time guidance
- Simple markdown rendering (bold, italic, code, lists)
- "Thinking..." indicator during AI response

## Backend Implementation (BUILT)

**Files**:
- `services/backend/src/api/v1/endpoints/chat.py` — 4 REST endpoints (message, history, confirm, reject)
- `services/backend/src/core/chat_tools.py` — Tool registry, keyword intent detection, tool execution
- `services/backend/src/api/v1/router.py` — chat router mounted at `/chat`

**Current approach**: Keyword-based intent detection (no external AI SDK deps). Tools execute against real backend services (repos, Redis, OMS gateway). T0 tools return real data immediately; T1-T3 tools return proposals awaiting confirmation.

**Provider interface**: Ready for AI SDK integration — replace `detect_intent()` with Claude/OpenAI tool calling. The `AIProvider` ABC and `ClaudeProvider`/`OpenAIProvider` implementations are deferred until API keys are configured.

## Safety Guardrails

1. **Tool calls return proposals, not executions** — AI says "I'll place this order", frontend renders confirmation card, user confirms with PIN
2. **Kill switch overrides AI** — If active, all order tools return error
3. **No retry escalation** — If tool fails, AI reports failure, does NOT auto-retry
4. **No chain execution** — Multiple orders need individual confirmation each
5. **Quantity caps** — AI-initiated orders capped at configurable % of manual limits
6. **Rate limited** — Same `BrokerRateLimiter` as manual orders
7. **Full audit trail** — Every AI action logged to `audit-events` Kafka
8. **SEBI compliance** — AI orders get same `algo_id` treatment, logged with `source: "ai_chat"`

## nginx Configuration

SSE proxy block in `services/frontend/nginx.conf` (must come before generic `/api/` block):

```nginx
location /api/v1/chat {
    proxy_pass http://forge:8000/api/v1/chat;
    proxy_http_version 1.1;
    proxy_set_header Connection '';
    proxy_buffering off;
    proxy_cache off;
    proxy_read_timeout 300s;
    add_header X-Accel-Buffering no;
}
```

## Telegram Integration (BUILT)

**File**: `services/telegram-bot/src/bot.py`

The Telegram bot routes free-form messages through the same forge `/api/v1/chat` endpoints. Shares tool definitions, safety tiers, and audit logging with the web frontend.

- **Auth**: JWT-based via `_ensure_auth()` (lazy login with `TELEGRAM_API_USER`/`TELEGRAM_API_PASSWORD`)
- **Conversation tracking**: `_chat_conversations[chat_id]` maps Telegram chat → forge conversation ID
- **Rendering**: `_render_chat_response()` formats multi-part messages for Telegram (text + tool results)
- **Confirmations**: T1-T3 tools show inline keyboard (`Confirm`/`Cancel`). Callbacks: `ai_confirm:conv_id:tool_id`, `ai_reject:conv_id:tool_id`
- **Fallback**: If forge API is unavailable, falls back to Claude Code CLI

## Related

- [ADR-009: Frontend UI Rewrite](../adr/ADR-009-frontend-ui-rewrite.md) — includes AI Chat as Phase 6
- `services/frontend/src/config.ts` — `AI_CHAT_ENABLED` runtime flag
- `services/frontend/src/pages/chat/ChatPage.tsx` — frontend implementation
- `services/telegram-bot/src/bot.py` — Telegram AI chat integration
