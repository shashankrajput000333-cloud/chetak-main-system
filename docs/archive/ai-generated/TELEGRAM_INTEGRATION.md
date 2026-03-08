> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Telegram Integration Guide

## Overview

Telegram bot integration for real-time notifications, P&L updates, and trading summaries.

## Features

### 1. Real-Time Notifications
- ✅ Trade alerts (opened/closed)
- ✅ Order fill notifications
- ✅ Position updates
- ✅ Error alerts

### 2. Scheduled Updates
- ✅ P&L summary (every 30 minutes)
- ✅ Ongoing trades summary (every hour)
- ✅ Daily summary (3:45 PM IST)

### 3. On-Demand Reports
- ✅ Current P&L summary
- ✅ Ongoing trades
- ✅ Daily summary

## Architecture

### Implementation Locations

**Notification Channel Registration:**
- Location: `services/worker/src/notifications/channels/builtin_channels.py`
- Registry: `@register_channel("telegram")` decorator
- Telegram integration implemented as a pluggable notification channel

**Notification Tasks:**
- Location: `services/worker/src/tasks/notification_tasks.py`
- Celery tasks for async notification delivery
- Queue: `notifications` (low priority)

**Configuration:**
- Location: `services/backend/src/core/config.py`
- Environment variables for bot token and chat ID

**Celery Beat Schedule:**
- Location: `services/worker/src/celery_app.py`
- EOD summary at 15:45 IST (task: `eod-summary-report`)

## Setup

### 1. Create Telegram Bot

1. Open Telegram and search for `@BotFather`
2. Send `/newbot` command
3. Follow instructions to create bot
4. Save the bot token

### 2. Get Chat ID

1. Start a chat with your bot
2. Send a message to your bot
3. Visit: `https://api.telegram.org/bot<YOUR_BOT_TOKEN>/getUpdates`
4. Find `chat.id` in the response

### 3. Configure Environment

Add to `.env`:
```bash
TELEGRAM_BOT_TOKEN=your_bot_token_here
TELEGRAM_CHAT_ID=your_chat_id_here
TELEGRAM_ENABLED=true
```

## Notification Types

### 1. Trade Opened Alert

```
🟢 Trade Opened

📈 Instrument: NSE:NIFTY 50
📊 Side: BUY
🔢 Quantity: 50
💵 Entry Price: ₹19,500.00
🛑 Stop Loss: ₹19,110.00
🎯 Target: ₹20,280.00
🤖 Broker: Zerodha
⏰ Time: 2024-01-15 10:30:45
```

### 2. Trade Closed Alert

```
🔴 Trade Closed

📈 Instrument: NSE:NIFTY 50
📊 Side: BUY
🔢 Quantity: 50
💵 Entry Price: ₹19,500.00
💵 Exit Price: ₹19,600.00
💰 P&L: ₹5,000.00 (5.13%)
⏱️ Duration: 45 min
🎯 Exit Reason: TARGET
🤖 Broker: Zerodha
⏰ Time: 2024-01-15 11:15:30
```

### 3. Order Fill Alert

```
✅ Order Filled

📈 Instrument: NSE:NIFTY 50
📊 Side: BUY
🔢 Quantity: 50
💵 Price: ₹19,500.00
⚡ Latency: 45.2ms
🤖 Broker: Zerodha
⏰ Time: 10:30:45
```

### 4. P&L Summary

```
💰 P&L Summary - Current

💵 Realized P&L: ₹12,500.00
📊 Unrealized P&L: ₹2,500.00
💰 Total P&L: ₹15,000.00

💸 Charges:
   • Commission: ₹450.00
   • STT: ₹125.00
   • Stamp Duty: ₹50.00
   • GST: ₹81.00
   • Total: ₹706.00

💎 Net P&L: ₹14,294.00

📈 By Instrument:
   🟢 NSE:NIFTY 50: ₹8,000.00
   🟢 NSE:BANKNIFTY: ₹4,500.00

⏰ Time: 2024-01-15 14:30:00
```

### 5. Ongoing Trades Summary

```
📊 Ongoing Trades Summary

🔢 Open Positions: 3
💰 Total Unrealized P&L: ₹2,500.00

1. NSE:NIFTY 50
   Side: BUY | Qty: 50
   Entry: ₹19,500.00 | Current: ₹19,550.00
   🟢 P&L: ₹2,500.00 (2.56%)

2. NSE:BANKNIFTY
   Side: SELL | Qty: -25
   Entry: ₹45,200.00 | Current: ₹45,100.00
   🟢 P&L: ₹2,500.00 (2.21%)

⏰ Time: 14:30:00
```

### 6. Daily Summary

```
📊 Daily Trading Summary
📅 Date: 2024-01-15

🔢 Trading Statistics:
   • Total Trades: 45
   • Winning Trades: 28
   • Losing Trades: 17
   • Win Rate: 62.22%

💰 P&L:
   • Realized: ₹12,500.00
   • Unrealized: ₹2,500.00
   • Net P&L: ₹14,294.00

📈 Orders:
   • Total: 67
   • Filled: 45
   • Rejected: 2

⏰ Generated: 2024-01-15 15:30:00
```

## Integration Points

### Notification Channel

The Telegram channel is registered using the registry pattern:

```python
# services/worker/src/notifications/channels/builtin_channels.py
from chetak_notifications import register_channel

@register_channel("telegram")
class TelegramChannel:
    async def send(self, message: str) -> None:
        # Send message via Telegram API
        pass
```

### Celery Tasks

Notification tasks are queued via Celery:

```python
# services/worker/src/tasks/notification_tasks.py
from celery import shared_task

@shared_task
def send_telegram(message: str):
    # Send Telegram notification
    pass

@shared_task
def send_eod_summary():
    # Generate and send EOD summary
    pass
```

### Scheduled Tasks

EOD summary is scheduled in Celery Beat:

```python
# From services/worker/src/celery_app.py
beat_schedule = {
    "eod-summary-report": {
        "task": "worker.send_eod_summary",
        "schedule": crontab(hour=15, minute=45),  # 3:45 PM IST
        "options": {"queue": "notifications"},
    },
}
```

## Configuration

### Environment Variables

```bash
# Telegram Configuration
TELEGRAM_BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrsTUVwxyz
TELEGRAM_CHAT_ID=123456789
TELEGRAM_ENABLED=true
```

### Settings

Configuration is in `services/backend/src/core/config.py`:

```python
TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID: str = os.getenv("TELEGRAM_CHAT_ID", "")
TELEGRAM_ENABLED: bool = os.getenv("TELEGRAM_ENABLED", "false").lower() == "true"
```

## Message Formatting

### HTML Formatting
- `<b>Bold</b>`
- `<i>Italic</i>`
- `<code>Code</code>`
- Emojis for visual appeal

### Emoji Usage
- 🟢 Green (profit, success)
- 🔴 Red (loss, error)
- 📊 Charts/Data
- 💰 Money/P&L
- ⚡ Speed/Latency
- ✅ Success
- ⚠️ Warning
- 📈 Upward trend
- 📉 Downward trend

## Error Handling

- Graceful failure if Telegram unavailable
- Logs errors without breaking system
- Continues operation if notifications fail
- Retry logic for failed messages (via Celery)

## Security

- Bot token stored in environment variables
- Chat ID validation
- Rate limiting (Telegram API limits: 30 messages/second)
- No sensitive data in messages (no API keys, passwords)

## Usage Examples

### Manual Notification via API

```bash
# Test Telegram connection
curl -X POST "http://localhost:8000/api/v1/notifications/telegram/test?message=Hello" \
  -H "Authorization: Bearer YOUR_TOKEN"

# Send P&L summary
curl -X POST "http://localhost:8000/api/v1/notifications/pnl-summary?force=true" \
  -H "Authorization: Bearer YOUR_TOKEN"

# Send ongoing trades
curl -X POST "http://localhost:8000/api/v1/notifications/ongoing-trades" \
  -H "Authorization: Bearer YOUR_TOKEN"

# Send daily summary
curl -X POST "http://localhost:8000/api/v1/notifications/daily-summary/2024-01-15" \
  -H "Authorization: Bearer YOUR_TOKEN"

# Get notification status
curl -X GET "http://localhost:8000/api/v1/notifications/status" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

## Troubleshooting

### Messages Not Sending
1. Check `TELEGRAM_ENABLED=true` in config
2. Verify bot token is correct
3. Verify chat ID is correct
4. Check Celery worker is running
5. Review worker logs for errors

### Wrong Chat Receiving Messages
1. Verify `TELEGRAM_CHAT_ID` in environment
2. Use `/getUpdates` API to confirm chat ID
3. Check for multiple bot instances

### Rate Limiting
1. Telegram limit: 30 messages/second
2. Implement message batching if needed
3. Use exponential backoff for retries

## Conclusion

Telegram integration provides:
- ✅ Real-time trade alerts
- ✅ P&L updates
- ✅ Ongoing trades summary
- ✅ Daily summaries (3:45 PM IST)
- ✅ Error notifications
- ✅ Easy monitoring on mobile
- ✅ Registry-based extensibility
- ✅ Celery async delivery

Perfect for staying updated on trading activities!
