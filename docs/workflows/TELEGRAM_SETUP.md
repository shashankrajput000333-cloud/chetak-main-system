# Telegram Notifications Setup

This guide explains how to set up Telegram notifications for Chetak Trading Platform CI/CD.

## Overview

The platform supports two modes of Telegram integration:

### 1. Passive Notifications (GitHub Actions)
- **Daily Health Check**: Runs at 6:00 AM IST - test results and health status
- **Weekly Report**: Runs Sunday 7:00 AM IST - includes security scan results
- **Failure Alerts**: Immediate notification when tests fail

### 2. Interactive Bot (Menu-driven)
- `/menu` - Interactive control panel with buttons
- `/tests` - Trigger test suite
- `/report` - Generate reports (daily/weekly/full)
- `/security` - Run security scan
- `/status` - Check workflow status

## Setup Steps

### 1. Create a Telegram Bot

1. Open Telegram and search for **@BotFather**
2. Send `/newbot` command
3. Follow the prompts:
   - Give your bot a name (e.g., "Chetak CI Bot")
   - Give it a username (e.g., "chetak_ci_bot")
4. Save the **API Token** provided (looks like `123456789:ABCdefGHIjklMNOpqrsTUVwxyz`)

### 2. Get Your Chat ID

#### For a Private Chat:
1. Start a chat with your new bot
2. Send any message to the bot
3. Open this URL in your browser (replace `YOUR_BOT_TOKEN`):
   ```
   https://api.telegram.org/botYOUR_BOT_TOKEN/getUpdates
   ```
4. Find `"chat":{"id":YOUR_CHAT_ID}` in the response

#### For a Group:
1. Add your bot to the group
2. Make the bot an admin (optional but recommended)
3. Send a message in the group mentioning the bot
4. Use the same getUpdates URL above
5. The chat ID will be negative for groups (e.g., `-123456789`)

### 3. Configure GitHub Secrets

Go to your repository **Settings > Secrets and variables > Actions** and add:

| Secret Name | Value |
|-------------|-------|
| `TELEGRAM_BOT_TOKEN` | Your bot token from step 1 |
| `TELEGRAM_CHAT_ID` | Your chat ID from step 2 |

### 4. Optional: Staging URL

If you have a staging environment, add:

| Secret Name | Value |
|-------------|-------|
| `STAGING_URL` | Your staging URL (e.g., `https://staging.chetak.example.com`) |

## Manual Trigger

You can manually trigger a report from **Actions > Scheduled Report > Run workflow**:

- **daily**: Quick health check and test results
- **weekly**: Full report including security scan
- **full**: Everything

## Local Usage

Use the notification script locally:

```bash
# Set environment variables
export TELEGRAM_BOT_TOKEN="your-bot-token"
export TELEGRAM_CHAT_ID="your-chat-id"

# Send a simple message
./scripts/notify-telegram.sh "Hello from Chetak!"

# Send typed messages
./scripts/notify-telegram.sh --type success "Deploy completed"
./scripts/notify-telegram.sh --type error "Build failed"
./scripts/notify-telegram.sh --type warning "Low disk space"

# Send from file
echo "Test report content" > /tmp/report.txt
./scripts/notify-telegram.sh --file /tmp/report.txt
```

## Message Types

| Type | Emoji | Usage |
|------|-------|-------|
| `success` | ✅ | Successful operations |
| `error` | ❌ | Failures and errors |
| `warning` | ⚠️ | Warnings |
| `info` | ℹ️ | Informational |
| `alert` | 🚨 | Critical alerts |
| `deploy` | 🚀 | Deployment notifications |
| `test` | 🧪 | Test results |

## Sample Messages

### Daily Report
```
📋 Chetak Trading Platform
📅 Daily Health Check

Status: ✅ All Checks Passed
━━━━━━━━━━━━━━━━━━━━━

🧪 Test Results
• Backend: ✅ 142 passed, 0 failed
• Frontend: ✅ 56 passed, 0 failed

━━━━━━━━━━━━━━━━━━━━━
🔗 View Details
```

### Weekly Report
```
📊 Chetak Trading Platform
📅 Weekly Report

Status: ✅ All Checks Passed
━━━━━━━━━━━━━━━━━━━━━

🧪 Test Results
• Backend: ✅ 142 passed, 0 failed
• Frontend: ✅ 56 passed, 0 failed

🔒 Security Scan
• Vulnerabilities: 0
• Critical: 0

━━━━━━━━━━━━━━━━━━━━━
🔗 View Details
```

### Failure Alert
```
🚨 ALERT: Chetak CI Failure

Scheduled tests have failed!

🔗 View Logs
```

## Troubleshooting

### Bot not responding
- Ensure you've started a chat with the bot (send `/start`)
- Check the bot token is correct
- Verify the chat ID is correct

### Messages not sending
- Check GitHub Actions logs for error details
- Verify secrets are set correctly
- Test with the manual trigger first

### Group messages not working
- Make sure the bot is added to the group
- For private groups, bot must be admin
- Group chat IDs are negative numbers

### Rate limiting
- Telegram limits: ~30 messages/second per bot
- For high-frequency alerts, consider batching

## Integration Examples

### In Shell Scripts
```bash
# After deployment
./scripts/notify-telegram.sh --type deploy "v1.2.3 deployed to production

Changes:
- Feature A
- Bug fix B

Deployed by: $USER"
```

### In Python
```python
import requests
import os

def notify_telegram(message: str, msg_type: str = "info"):
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]

    emojis = {"success": "✅", "error": "❌", "warning": "⚠️"}
    emoji = emojis.get(msg_type, "ℹ️")

    requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={
            "chat_id": chat_id,
            "text": f"{emoji} {message}",
            "parse_mode": "Markdown"
        }
    )

# Usage
notify_telegram("Backtest completed: 15% return", "success")
```

## Security Notes

- Never commit bot tokens to the repository
- Use GitHub Secrets for all sensitive values
- Consider creating a dedicated bot for CI/CD
- Review bot permissions regularly

---

## Interactive Bot Setup

The interactive bot provides a menu-driven interface for triggering CI/CD tasks directly from Telegram.

### Prerequisites

1. Bot token (from steps above)
2. GitHub Personal Access Token with `repo` and `workflow` scopes
3. Your GitHub repository name

### Create GitHub Token

1. Go to GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic)
2. Click "Generate new token (classic)"
3. Select scopes:
   - `repo` (full control)
   - `workflow` (update GitHub Action workflows)
4. Copy the token

### Run Locally

```bash
cd services/telegram-bot

# Create .env file
cp .env.example .env

# Edit .env with your values:
# TELEGRAM_BOT_TOKEN=your-bot-token
# TELEGRAM_ALLOWED_CHAT_IDS=your-chat-id
# GITHUB_TOKEN=ghp_your_token
# GITHUB_REPO=username/chetak-main-system

# Install dependencies
pip install -r requirements.txt

# Run
python -m src.bot
```

### Run with Docker

```bash
# Add to your .env file in project root:
TELEGRAM_BOT_TOKEN=your-bot-token
TELEGRAM_ALLOWED_CHAT_IDS=your-chat-id
GITHUB_TOKEN=ghp_your_token
GITHUB_REPO=username/chetak-main-system

# Start the bot
docker compose -f infrastructure/docker/docker-compose.yml --profile telegram up -d messenger

# Check logs
docker logs -f chetak-messenger
```

### Bot Commands

| Command | Description |
|---------|-------------|
| `/start` | Welcome message and help |
| `/menu` | Interactive button menu |
| `/tests` | Trigger CI test workflow |
| `/report` | Choose report type to generate |
| `/security` | Trigger security scan |
| `/status` | Show recent workflow runs |
| `/help` | Show help message |

### Menu Options

The `/menu` command shows an interactive panel:

```
🎛️ Chetak Control Panel

┌─────────────────┬─────────────────┐
│ 🧪 Run Tests    │ 📊 Status       │
├─────────────────┼─────────────────┤
│ 📋 Daily Report │ 📈 Weekly Report│
├─────────────────┼─────────────────┤
│ 🔒 Security Scan│ 🔄 Full Report  │
├─────────────────┼─────────────────┤
│ 📦 Build Status │ 🌐 Health Check │
└─────────────────┴─────────────────┘
```

### Restrict Access

To restrict bot access to specific users/groups:

1. Get your chat ID (see steps above)
2. Set `TELEGRAM_ALLOWED_CHAT_IDS` as comma-separated list:
   ```
   TELEGRAM_ALLOWED_CHAT_IDS=123456789,-987654321
   ```
   - Positive numbers: User chat IDs
   - Negative numbers: Group chat IDs

### Troubleshooting Interactive Bot

#### Bot not responding to commands
- Ensure bot is running: `docker logs chetak-messenger`
- Check token is correct
- Verify you started a chat with the bot

#### Workflows not triggering
- Check GitHub token has `workflow` scope
- Verify `GITHUB_REPO` format: `owner/repo-name`
- Check workflow files exist in `.github/workflows/`

#### "Unauthorized" message
- Your chat ID is not in `TELEGRAM_ALLOWED_CHAT_IDS`
- Get your chat ID and add it to the list
