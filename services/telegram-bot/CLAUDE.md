# Telegram Bot / Messenger - Claude Code Context

> Auto-loaded when working in `services/telegram-bot/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
# Local (requires TELEGRAM_BOT_TOKEN in .env)
cd services/telegram-bot && python -m src.bot

# Docker (optional profile)
docker compose -f infrastructure/docker/docker-compose.yml --profile telegram up -d
```

## Architecture

Single-file bot (`src/bot.py`, ~850 lines) using `python-telegram-bot` v20.7. AI chat via forge `/api/v1/chat` endpoints. Queries forge REST API for trading data. Falls back to Claude Code CLI for dev commands.

```
src/
├── __init__.py
└── bot.py              # All handlers, config, API client, CLI runner
```

## Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| `python-telegram-bot` | 20.7 | Telegram Bot API framework |
| `httpx` | >=0.25,<1.0 | Async HTTP client for forge API |
| `python-dotenv` | 1.0.0 | .env loading for local dev |

## Commands (11)

| Command | Handler | Description |
|---------|---------|-------------|
| `/start`, `/help` | `start()` | Welcome message with command list |
| `/menu` | `menu()` | Inline keyboard with quick actions |
| `/pnl` | `pnl_command()` | Live P&L from `GET /api/v1/trading/live-pnl` |
| `/positions` | `positions_command()` | Open positions from `GET /api/v1/trading/positions` |
| `/kill` | `kill_command()` | Kill switch status from `GET /api/v1/admin/kill-switch` |
| `/test` | `test_all()` | Run backend + frontend tests |
| `/backend` | `test_backend()` | Run backend tests only |
| `/frontend` | `test_frontend()` | Run frontend tests only |
| `/sh <cmd>` | `shell_command()` | Whitelisted shell commands (see `SAFE_COMMANDS`) |
| `/claude <prompt>` | `claude_command()` | Claude Code CLI (`claude --print -p`) |
| `/status` | `status_command()` | Claude CLI version + backend test count |

**Free-form messages**: Any non-command text is routed to forge AI chat API (`POST /api/v1/chat/message`). Falls back to Claude Code CLI if forge is unavailable.

## Configuration

| Env Var | Required | Default | Description |
|---------|----------|---------|-------------|
| `TELEGRAM_BOT_TOKEN` | Yes | — | BotFather token |
| `TELEGRAM_ALLOWED_CHAT_IDS` | No | _(all allowed)_ | Comma-separated whitelist of chat IDs |
| `BACKEND_URL` | No | `http://backend:8000` | Forge API base URL (Docker: `http://forge:8000`) |
| `TELEGRAM_API_USER` | No | `admin` | Forge API username for JWT auth |
| `TELEGRAM_API_PASSWORD` | No | `admin123` | Forge API password for JWT auth. **Change in production** — matches bootstrap `--password` arg |
| `CLAUDE_WORKING_DIR` | No | repo root | Working directory for shell/Claude commands |

## API Integration

### Auth
Bot authenticates to forge via JWT. `_ensure_auth()` calls `POST /api/v1/auth/login` with configured credentials (`TELEGRAM_API_USER` / `TELEGRAM_API_PASSWORD`). Token cached in `_jwt_token` global, auto-retries on 401.

### HTTP Helpers
- `_api_get(path)` — GET with auth headers, 10s timeout, 401 retry
- `_api_post(path, data)` — POST with auth headers, 30s timeout, 401 retry
- Both return parsed JSON or `{"error": "..."}` on failure

### AI Chat Flow
1. Free-form message → `handle_message()` → `POST /api/v1/chat/message`
2. Conversation ID stored per-chat in `_chat_conversations[chat_id]`
3. Response rendered via `_render_chat_response()`: text parts joined, tool results formatted, T1-T3 tools show inline confirm/cancel keyboard
4. Confirm callback → `POST /api/v1/chat/confirm/{conv_id}` with tool_id + PIN
5. Reject callback → `POST /api/v1/chat/reject/{conv_id}`
6. Falls back to Claude Code CLI if forge API is unavailable

## Safety

- **Chat ID whitelist**: `TELEGRAM_ALLOWED_CHAT_IDS` restricts who can use the bot. Empty = all allowed (dev mode).
- **Shell command whitelist**: `/sh` only accepts keys from `SAFE_COMMANDS` dict (9 pre-defined commands). No arbitrary shell execution.
- **Forbidden patterns**: Claude prompts are scanned for `rm -rf`, `DROP TABLE`, `DELETE FROM`, `--password`, `--token`, `export AWS`, `export SECRET`.
- **Prompt length cap**: Max 500 characters for Claude prompts.
- **Message truncation**: Responses truncated to 4000 characters (Telegram limit is 4096).

## Gotchas

- **`BACKEND_URL` default is `http://backend:8000`**: Docker service name is `forge` not `backend`. Docker compose sets `BACKEND_URL=http://forge:8000` explicitly. Local dev needs `http://localhost:8000`.
- **JWT auth for forge API**: Bot authenticates via `_ensure_auth()` (lazy login with configured creds). Token cached in module global `_jwt_token`. On 401, token is cleared and re-login attempted once.
- **Claude CLI must be available**: `/claude` and free-form messages call `claude --print -p`. In Docker, Claude CLI is NOT installed — these commands return "Not found". Only works when bot runs locally.
- **Bare `except:` clauses**: Several handlers have bare `except:` for Telegram markdown parse errors (fallback to plain text). These swallow all exceptions — don't add business logic inside try blocks that use this pattern.
- **`avg_price_paisa` division**: `/positions` handler divides `avg_price_paisa` by 100 for display. If backend response format changes (paisa→rupees), this will double-convert.
- **AI chat conversation memory**: `_chat_conversations[chat_id]` maps Telegram chat → forge conversation ID. In-memory only — lost on restart. Forge stores actual message history.
- **Inline keyboard callback parsing**: `button_callback()` splits on `:`. Quick actions: `type:value`. AI chat: `ai_confirm:conv_id:tool_id` and `ai_reject:conv_id:tool_id`. New actions must follow these conventions.
- **AI chat PIN handling**: T2/T3 confirm uses configured `api_password` as PIN (simplified). Production should prompt user for actual trading PIN via Telegram message.
- **Docker profile**: Bot only starts with `--profile telegram`. Not in default compose up.
- **No unit tests**: This service has no test suite. Bot commands are tested manually via Telegram.
