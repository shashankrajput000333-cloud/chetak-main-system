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

Single-file bot (`src/bot.py`, ~677 lines) using `python-telegram-bot` v20.7. Queries forge REST API for trading data. Runs Claude Code CLI for dev commands.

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

**Free-form messages**: Any non-command text is passed to Claude Code CLI.

## Configuration

| Env Var | Required | Default | Description |
|---------|----------|---------|-------------|
| `TELEGRAM_BOT_TOKEN` | Yes | — | BotFather token |
| `TELEGRAM_ALLOWED_CHAT_IDS` | No | _(all allowed)_ | Comma-separated whitelist of chat IDs |
| `BACKEND_URL` | No | `http://backend:8000` | Forge API base URL (Docker: `http://forge:8000`) |
| `CLAUDE_WORKING_DIR` | No | repo root | Working directory for shell/Claude commands |

## API Integration

`_api_get(path)` queries forge REST API via httpx:
- Base URL: `{BACKEND_URL}/api/v1{path}`
- Timeout: 10s
- No auth (bot runs in trusted Docker network)
- Returns parsed JSON or `{"error": "..."}` on failure

## Safety

- **Chat ID whitelist**: `TELEGRAM_ALLOWED_CHAT_IDS` restricts who can use the bot. Empty = all allowed (dev mode).
- **Shell command whitelist**: `/sh` only accepts keys from `SAFE_COMMANDS` dict (9 pre-defined commands). No arbitrary shell execution.
- **Forbidden patterns**: Claude prompts are scanned for `rm -rf`, `DROP TABLE`, `DELETE FROM`, `--password`, `--token`, `export AWS`, `export SECRET`.
- **Prompt length cap**: Max 500 characters for Claude prompts.
- **Message truncation**: Responses truncated to 4000 characters (Telegram limit is 4096).

## Gotchas

- **`BACKEND_URL` default is `http://backend:8000`**: Docker service name is `forge` not `backend`. Docker compose sets `BACKEND_URL=http://forge:8000` explicitly. Local dev needs `http://localhost:8000`.
- **No authentication to forge API**: Bot assumes trusted network. If forge is exposed publicly, bot requests would bypass JWT auth. Only deploy in Docker internal network.
- **Claude CLI must be available**: `/claude` and free-form messages call `claude --print -p`. In Docker, Claude CLI is NOT installed — these commands return "Not found". Only works when bot runs locally.
- **Bare `except:` clauses**: Several handlers have bare `except:` for Telegram markdown parse errors (fallback to plain text). These swallow all exceptions — don't add business logic inside try blocks that use this pattern.
- **`avg_price_paisa` division**: `/positions` handler divides `avg_price_paisa` by 100 for display. If backend response format changes (paisa→rupees), this will double-convert.
- **No conversation memory**: Each message is independent. Bot does not maintain chat history or session state.
- **Inline keyboard callback parsing**: `button_callback()` splits on `:` — callback data format is `type:value`. New actions must follow this convention.
- **Docker profile**: Bot only starts with `--profile telegram`. Not in default compose up.
