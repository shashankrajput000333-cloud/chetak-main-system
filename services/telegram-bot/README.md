# Chetak Telegram Bot

Interactive Telegram bot for CI/CD control and monitoring.

## Features

- **Interactive Menu**: Button-based interface for common tasks
- **Workflow Triggers**: Run tests, security scans, and reports
- **Status Monitoring**: Check recent workflow runs
- **Access Control**: Restrict to authorized users/groups

## Quick Start

```bash
# Install
pip install -r requirements.txt

# Configure
cp .env.example .env
# Edit .env with your tokens

# Run
python -m src.bot
```

## Commands

| Command | Description |
|---------|-------------|
| `/menu` | Interactive control panel |
| `/tests` | Trigger test suite |
| `/report` | Generate reports |
| `/security` | Run security scan |
| `/status` | Check workflow status |

## Configuration

| Variable | Required | Description |
|----------|----------|-------------|
| `TELEGRAM_BOT_TOKEN` | Yes | Bot token from @BotFather |
| `TELEGRAM_ALLOWED_CHAT_IDS` | No | Comma-separated allowed chat IDs |
| `GITHUB_TOKEN` | Yes* | Personal access token with `workflow` scope |
| `GITHUB_REPO` | Yes* | Repository in `owner/repo` format |

*Required for triggering workflows

## Docker

The telegram-bot is gated behind the `telegram` Docker profile and will not start without a valid `TELEGRAM_BOT_TOKEN`.

```bash
docker compose -f infrastructure/docker/docker-compose.yml --profile telegram up -d telegram-bot
```

## Documentation

See [TELEGRAM_SETUP.md](../../docs/workflows/TELEGRAM_SETUP.md) for detailed setup instructions.
