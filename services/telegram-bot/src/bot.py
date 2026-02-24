#!/usr/bin/env python3
"""
Chetak Trading Platform - Telegram Bot
Local command execution and Claude Code integration.
"""
from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass
from pathlib import Path

import httpx
from telegram import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

MAX_MESSAGE_LENGTH = 4000
MAX_PROMPT_LENGTH = 500

# Safe command whitelist for /sh command
SAFE_COMMANDS = {
    "status": "git status -s",
    "log": "git log --oneline -10",
    "test-backend": "cd services/backend && pytest tests/ -v --tb=short",
    "test-frontend": "cd services/frontend && npm test",
    "lint": "ruff check services/ --output-format=concise",
    "lint-fix": "ruff check services/ --fix",
    "type-check": "mypy services/backend/src/",
    "docker-ps": "docker ps --format \"table {{.Names}}\\t{{.Status}}\"",
    "disk": "df -h | head -5",
}

# Forbidden patterns in prompts
FORBIDDEN_PATTERNS = [
    "rm -rf",
    "DROP TABLE",
    "DELETE FROM",
    "--password",
    "--token",
    "export AWS",
    "export SECRET",
]


@dataclass
class Config:
    telegram_token: str
    allowed_chat_ids: list[int]
    working_dir: str
    backend_url: str

    @classmethod
    def from_env(cls) -> Config:
        allowed_ids = os.getenv("TELEGRAM_ALLOWED_CHAT_IDS", "")
        default_dir = str(Path(__file__).parent.parent.parent.parent)
        return cls(
            telegram_token=os.environ["TELEGRAM_BOT_TOKEN"],
            allowed_chat_ids=[int(x) for x in allowed_ids.split(",") if x.strip()],
            working_dir=os.getenv("CLAUDE_WORKING_DIR", default_dir),
            backend_url=os.getenv("BACKEND_URL", "http://backend:8000"),
        )


config: Config | None = None


def is_authorized(chat_id: int) -> bool:
    if not config or not config.allowed_chat_ids:
        return True
    return chat_id in config.allowed_chat_ids


def truncate_message(text: str, max_length: int = MAX_MESSAGE_LENGTH) -> str:
    if len(text) <= max_length:
        return text
    return text[:max_length - 100] + "\n\n... (truncated)"


async def run_shell_command(command: str, working_dir: str, timeout: int = 300) -> str:
    """Run a shell command and return output."""
    try:
        process = await asyncio.create_subprocess_shell(
            command,
            cwd=working_dir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        stdout, stderr = await asyncio.wait_for(
            process.communicate(),
            timeout=timeout
        )

        output = stdout.decode("utf-8", errors="replace")
        if stderr:
            error_output = stderr.decode("utf-8", errors="replace")
            if error_output.strip():
                output += f"\n\n⚠️ Stderr:\n{error_output}"

        return output if output.strip() else "✅ Command completed (no output)"

    except TimeoutError:
        return f"⏱️ Command timed out after {timeout} seconds"
    except Exception as e:
        return f"❌ Error: {str(e)}"


async def run_claude_command(prompt: str, working_dir: str) -> str:
    """Run Claude Code CLI with a prompt."""
    try:
        env = os.environ.copy()
        env.pop("CLAUDECODE", None)

        process = await asyncio.create_subprocess_exec(
            "claude",
            "--print",
            "-p", prompt,
            cwd=working_dir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )

        stdout, stderr = await asyncio.wait_for(
            process.communicate(),
            timeout=300
        )

        output = stdout.decode("utf-8", errors="replace")
        if stderr:
            error_output = stderr.decode("utf-8", errors="replace")
            if error_output.strip():
                output += f"\n\n⚠️ Stderr:\n{error_output}"

        return output if output.strip() else "✅ Command completed (no output)"

    except TimeoutError:
        return "⏱️ Command timed out after 5 minutes"
    except FileNotFoundError:
        return "❌ Claude CLI not found"
    except Exception as e:
        return f"❌ Error: {str(e)}"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send welcome message."""
    if not update.effective_chat:
        return

    welcome_text = """
🤖 *Chetak Bot*

Trading ops and dev commands.

*Trading:*
/pnl - Live P&L summary
/positions - Open positions
/kill - Kill switch status

*Dev:*
/menu - Quick actions
/test - Run all tests
/backend - Backend tests
/frontend - Frontend tests
/sh <cmd> - Shell command
/claude <prompt> - Ask Claude Code
/status - Check status

*Or send any message* for Claude Code.
"""
    await update.message.reply_text(welcome_text, parse_mode="Markdown")


async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show quick action menu."""
    if not update.effective_chat or not is_authorized(update.effective_chat.id):
        await update.message.reply_text("⛔ Unauthorized")
        return

    keyboard = [
        [
            InlineKeyboardButton("🧪 All Tests", callback_data="test:all"),
            InlineKeyboardButton("🐍 Backend", callback_data="test:backend"),
        ],
        [
            InlineKeyboardButton("⚛️ Frontend", callback_data="test:frontend"),
            InlineKeyboardButton("🔍 Lint", callback_data="sh:ruff check services/ --output-format=concise"),
        ],
        [
            InlineKeyboardButton("📊 Git Status", callback_data="sh:git status -s"),
            InlineKeyboardButton("📝 Git Log", callback_data="sh:git log --oneline -5"),
        ],
        [
            InlineKeyboardButton("⚙️ Docker PS", callback_data="sh:docker ps --format \"table {{.Names}}\t{{.Status}}\""),
            InlineKeyboardButton("💾 Disk Space", callback_data="sh:df -h | head -5"),
        ],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text(
        "🎛️ *Quick Actions*",
        reply_markup=reply_markup,
        parse_mode="Markdown",
    )


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle button presses."""
    query = update.callback_query
    if not query or not query.data:
        return

    await query.answer()

    chat_id = query.message.chat_id if query.message else None
    if not chat_id or not is_authorized(chat_id):
        await query.edit_message_text("⛔ Unauthorized")
        return

    action_type, action_value = query.data.split(":", 1)

    if action_type == "test":
        if action_value == "all":
            await query.edit_message_text("🧪 Running all tests...")
            # Run backend and frontend tests
            backend_result = await run_shell_command(
                "cd services/backend && pytest tests/ -v --tb=short 2>&1 | tail -30",
                config.working_dir,
                timeout=180
            )
            frontend_result = await run_shell_command(
                "cd services/frontend && npm test -- --run 2>&1 | tail -20",
                config.working_dir,
                timeout=120
            )
            be = truncate_message(backend_result, 1500)
            fe = truncate_message(frontend_result, 1500)
            result = f"*Backend:*\n```\n{be}\n```\n\n*Frontend:*\n```\n{fe}\n```"
            try:
                await query.edit_message_text(result, parse_mode="Markdown")
            except:
                await query.edit_message_text(backend_result[:3000])

        elif action_value == "backend":
            await query.edit_message_text("🐍 Running backend tests...")
            result = await run_shell_command(
                "cd services/backend && pytest tests/ -v --tb=short 2>&1 | tail -50",
                config.working_dir,
                timeout=180
            )
            result = truncate_message(result)
            try:
                await query.edit_message_text(f"```\n{result}\n```", parse_mode="Markdown")
            except:
                await query.edit_message_text(result)

        elif action_value == "frontend":
            await query.edit_message_text("⚛️ Running frontend tests...")
            result = await run_shell_command(
                "cd services/frontend && npm test -- --run 2>&1 | tail -40",
                config.working_dir,
                timeout=120
            )
            result = truncate_message(result)
            try:
                await query.edit_message_text(f"```\n{result}\n```", parse_mode="Markdown")
            except:
                await query.edit_message_text(result)

    elif action_type == "sh":
        await query.edit_message_text("⏳ Running...")
        result = await run_shell_command(action_value, config.working_dir, timeout=60)
        result = truncate_message(result)
        try:
            await query.edit_message_text(f"```\n{result}\n```", parse_mode="Markdown")
        except:
            await query.edit_message_text(result)


async def test_all(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Run all tests."""
    if not update.effective_chat or not is_authorized(update.effective_chat.id):
        await update.message.reply_text("⛔ Unauthorized")
        return

    msg = await update.message.reply_text("🧪 Running all tests...")

    backend_result = await run_shell_command(
        "cd services/backend && pytest tests/ -v --tb=line 2>&1 | tail -30",
        config.working_dir,
        timeout=180
    )
    frontend_result = await run_shell_command(
        "cd services/frontend && npm test -- --run 2>&1 | tail -20",
        config.working_dir,
        timeout=120
    )

    be = truncate_message(backend_result, 1500)
    fe = truncate_message(frontend_result, 1500)
    result = f"🐍 *Backend:*\n```\n{be}\n```\n\n⚛️ *Frontend:*\n```\n{fe}\n```"
    try:
        await msg.edit_text(result, parse_mode="Markdown")
    except:
        await msg.edit_text(f"Backend:\n{backend_result[:1500]}\n\nFrontend:\n{frontend_result[:1500]}")


async def test_backend(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Run backend tests."""
    if not update.effective_chat or not is_authorized(update.effective_chat.id):
        await update.message.reply_text("⛔ Unauthorized")
        return

    msg = await update.message.reply_text("🐍 Running backend tests...")
    result = await run_shell_command(
        "cd services/backend && pytest tests/ -v --tb=short 2>&1 | tail -60",
        config.working_dir,
        timeout=180
    )
    result = truncate_message(result)
    try:
        await msg.edit_text(f"```\n{result}\n```", parse_mode="Markdown")
    except:
        await msg.edit_text(result)


async def test_frontend(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Run frontend tests."""
    if not update.effective_chat or not is_authorized(update.effective_chat.id):
        await update.message.reply_text("⛔ Unauthorized")
        return

    msg = await update.message.reply_text("⚛️ Running frontend tests...")
    result = await run_shell_command(
        "cd services/frontend && npm test -- --run 2>&1 | tail -50",
        config.working_dir,
        timeout=120
    )
    result = truncate_message(result)
    try:
        await msg.edit_text(f"```\n{result}\n```", parse_mode="Markdown")
    except:
        await msg.edit_text(result)


async def shell_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Run safe whitelisted shell commands."""
    if not update.effective_chat or not is_authorized(update.effective_chat.id):
        await update.message.reply_text("⛔ Unauthorized")
        return

    if not context.args:
        available = "\n".join([f"• `{k}`: {v}" for k, v in SAFE_COMMANDS.items()])
        await update.message.reply_text(
            f"Usage: /sh <command>\n\n*Available commands:*\n{available}",
            parse_mode="Markdown"
        )
        return

    command_key = context.args[0]

    if command_key not in SAFE_COMMANDS:
        await update.message.reply_text(
            f"❌ Unknown command: `{command_key}`\nUse /sh without arguments to see available commands.",
            parse_mode="Markdown"
        )
        return

    command = SAFE_COMMANDS[command_key]
    msg = await update.message.reply_text(f"⏳ Running: `{command}`", parse_mode="Markdown")

    result = await run_shell_command(command, config.working_dir)
    result = truncate_message(result)

    try:
        await msg.edit_text(f"```\n{result}\n```", parse_mode="Markdown")
    except:
        await msg.edit_text(result)


async def claude_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Run Claude Code with input validation."""
    if not update.effective_chat or not is_authorized(update.effective_chat.id):
        await update.message.reply_text("⛔ Unauthorized")
        return

    if not context.args:
        await update.message.reply_text("Usage: /claude <prompt>")
        return

    prompt = " ".join(context.args)

    # Validate prompt length
    if len(prompt) > MAX_PROMPT_LENGTH:
        await update.message.reply_text(f"❌ Prompt too long (max {MAX_PROMPT_LENGTH} characters)")
        return

    # Check for forbidden patterns
    for pattern in FORBIDDEN_PATTERNS:
        if pattern.lower() in prompt.lower():
            await update.message.reply_text(f"❌ Forbidden pattern detected: `{pattern}`", parse_mode="Markdown")
            return

    msg = await update.message.reply_text("🤖 Processing...")

    result = await run_claude_command(prompt, config.working_dir)
    result = truncate_message(result)

    try:
        await msg.edit_text(f"```\n{result}\n```", parse_mode="Markdown")
    except:
        await msg.edit_text(result)


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show status."""
    if not update.effective_chat:
        return

    msg = await update.message.reply_text("📊 Checking status...")

    # Check Claude CLI
    try:
        process = await asyncio.create_subprocess_exec(
            "claude", "--version",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await process.communicate()
        claude_status = f"✅ {stdout.decode().strip()}"
    except:
        claude_status = "❌ Not found"

    # Quick test counts
    backend_count = await run_shell_command(
        "cd services/backend && pytest tests/ --collect-only -q 2>/dev/null | tail -1",
        config.working_dir,
        timeout=30
    )

    status_text = f"""
📊 *Status*

• Working Dir: `{config.working_dir}`
• Claude CLI: {claude_status}
• Backend Tests: {backend_count.strip()}
• Chat ID: `{update.effective_chat.id}`
"""
    await msg.edit_text(status_text, parse_mode="Markdown")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle regular messages - pass to Claude Code with validation."""
    if not update.effective_chat or not is_authorized(update.effective_chat.id):
        return

    if not update.message or not update.message.text:
        return

    text = update.message.text.strip()
    if not text:
        return

    # Validate prompt length
    if len(text) > MAX_PROMPT_LENGTH:
        await update.message.reply_text(f"❌ Message too long (max {MAX_PROMPT_LENGTH} characters)")
        return

    # Check for forbidden patterns
    for pattern in FORBIDDEN_PATTERNS:
        if pattern.lower() in text.lower():
            await update.message.reply_text(f"❌ Forbidden pattern detected: `{pattern}`", parse_mode="Markdown")
            return

    msg = await update.message.reply_text("🤖 Processing...")

    result = await run_claude_command(text, config.working_dir)
    result = truncate_message(result)

    try:
        await msg.edit_text(f"```\n{result}\n```", parse_mode="Markdown")
    except:
        await msg.edit_text(result)


# ---------------------------------------------------------------------------
# Trading commands (query backend API)
# ---------------------------------------------------------------------------

async def _api_get(path: str) -> dict:
    """GET from the backend API. Returns parsed JSON or error dict."""
    url = f"{config.backend_url}/api/v1{path}"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            return resp.json()
    except httpx.HTTPStatusError as exc:
        return {"error": f"HTTP {exc.response.status_code}"}
    except Exception as exc:
        return {"error": str(exc)}


async def pnl_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show today's live P&L summary."""
    if not update.effective_chat or not is_authorized(update.effective_chat.id):
        await update.message.reply_text("Unauthorized")
        return

    msg = await update.message.reply_text("Fetching P&L...")
    data = await _api_get("/trading/live-pnl")
    if "error" in data:
        await msg.edit_text(f"Failed to fetch P&L: {data['error']}")
        return

    realized = data.get("total_realized_pnl", 0)
    unrealized = data.get("total_unrealized_pnl", 0)
    net = data.get("net_pnl", 0)
    open_orders = data.get("open_order_count", 0)
    filled_orders = data.get("filled_order_count", 0)
    positions = data.get("positions", [])

    sign = "+" if net >= 0 else ""
    text = (
        f"<b>Live P&amp;L</b>\n\n"
        f"<b>Realized:</b> Rs.{realized:,.2f}\n"
        f"<b>Unrealized:</b> Rs.{unrealized:,.2f}\n"
        f"<b>Net:</b> {sign}Rs.{net:,.2f}\n\n"
        f"<b>Open orders:</b> {open_orders}\n"
        f"<b>Filled orders:</b> {filled_orders}\n"
        f"<b>Positions:</b> {len(positions)}"
    )
    await msg.edit_text(text, parse_mode="HTML")


async def positions_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show open positions."""
    if not update.effective_chat or not is_authorized(update.effective_chat.id):
        await update.message.reply_text("Unauthorized")
        return

    msg = await update.message.reply_text("Fetching positions...")
    data = await _api_get("/trading/positions")
    if isinstance(data, dict) and "error" in data:
        await msg.edit_text(f"Failed to fetch positions: {data['error']}")
        return

    if not data:
        await msg.edit_text("No open positions.")
        return

    lines = ["<b>Open Positions</b>\n"]
    for p in data[:20]:
        symbol = p.get("symbol", "?")
        side = p.get("side", "?").upper()
        qty = p.get("quantity", 0)
        avg_price = p.get("avg_price_paisa", 0) / 100
        lines.append(f"  {side} {qty} x <b>{symbol}</b> @ Rs.{avg_price:,.2f}")

    if len(data) > 20:
        lines.append(f"\n... and {len(data) - 20} more")

    await msg.edit_text("\n".join(lines), parse_mode="HTML")


async def kill_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Check kill switch status."""
    if not update.effective_chat or not is_authorized(update.effective_chat.id):
        await update.message.reply_text("Unauthorized")
        return

    msg = await update.message.reply_text("Checking kill switch...")

    # Query the metrics endpoint for kill switch gauge
    url = f"{config.backend_url}/api/v1/admin/kill-switch"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                data = resp.json()
                active = data.get("active", False)
                reason = data.get("reason", "")
                triggered_by = data.get("triggered_by", "")
                if active:
                    text = (
                        f"<b>KILL SWITCH ACTIVE</b>\n\n"
                        f"<b>Reason:</b> {reason}\n"
                        f"<b>Triggered by:</b> {triggered_by}\n\n"
                        f"All trading is halted."
                    )
                else:
                    text = "<b>Kill Switch:</b> INACTIVE\n\nTrading is running normally."
            else:
                text = f"Kill switch endpoint returned HTTP {resp.status_code}"
    except Exception as exc:
        text = f"Failed to check kill switch: {exc}"

    await msg.edit_text(text, parse_mode="HTML")


async def post_init(application: Application) -> None:
    """Set up bot commands."""
    commands = [
        BotCommand("menu", "Quick actions"),
        BotCommand("pnl", "Live P&L summary"),
        BotCommand("positions", "Open positions"),
        BotCommand("kill", "Kill switch status"),
        BotCommand("test", "Run all tests"),
        BotCommand("backend", "Run backend tests"),
        BotCommand("frontend", "Run frontend tests"),
        BotCommand("sh", "Run shell command"),
        BotCommand("claude", "Ask Claude Code"),
        BotCommand("status", "Check status"),
        BotCommand("help", "Show help"),
    ]
    await application.bot.set_my_commands(commands)
    logger.info("Bot commands registered")


def main() -> None:
    """Start the bot."""
    global config

    from dotenv import load_dotenv
    load_dotenv()

    config = Config.from_env()
    logger.info(f"Working directory: {config.working_dir}")

    application = (
        Application.builder()
        .token(config.telegram_token)
        .post_init(post_init)
        .build()
    )

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", start))
    application.add_handler(CommandHandler("menu", menu))
    application.add_handler(CommandHandler("pnl", pnl_command))
    application.add_handler(CommandHandler("positions", positions_command))
    application.add_handler(CommandHandler("kill", kill_command))
    application.add_handler(CommandHandler("test", test_all))
    application.add_handler(CommandHandler("backend", test_backend))
    application.add_handler(CommandHandler("frontend", test_frontend))
    application.add_handler(CommandHandler("sh", shell_command))
    application.add_handler(CommandHandler("claude", claude_command))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(CallbackQueryHandler(button_callback))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("Starting Chetak Bot...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
