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
- ✅ Daily summary (3:30 PM IST)

### 3. On-Demand Reports
- ✅ Current P&L summary
- ✅ Ongoing trades
- ✅ Daily summary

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

## API Endpoints

### Test Telegram
```
POST /api/v1/notifications/telegram/test?message=Test
```

### Send P&L Summary
```
POST /api/v1/notifications/pnl-summary?force=true
```

### Send Ongoing Trades
```
POST /api/v1/notifications/ongoing-trades
```

### Send Daily Summary
```
POST /api/v1/notifications/daily-summary/2024-01-15
```

### Get Status
```
GET /api/v1/notifications/status
```

## Scheduled Tasks

### Automatic Updates

1. **P&L Updates**: Every 30 minutes
   - Realized and unrealized P&L
   - Charges breakdown
   - Net P&L

2. **Ongoing Trades**: Every hour
   - List of open positions
   - Current P&L for each position

3. **Daily Summary**: 3:30 PM IST
   - Complete trading day summary
   - All statistics
   - P&L breakdown

## Integration Points

### Order Fill Notification
```python
from app.core.telegram_integration import notify_order_filled

# When order is filled
await notify_order_filled({
    "instrument": "NSE:NIFTY 50",
    "side": "BUY",
    "filled_quantity": 50,
    "average_price": 19500.0,
    "execution_latency_ms": 45.2,
    "broker": "zerodha"
})
```

### Trade Notification
```python
from app.core.telegram_integration import notify_trade_opened, notify_trade_closed

# When trade opens
await notify_trade_opened({
    "instrument": "NSE:NIFTY 50",
    "side": "BUY",
    "quantity": 50,
    "entry_price": 19500.0,
    "stop_loss": 19110.0,
    "target": 20280.0,
    "broker": "zerodha"
})

# When trade closes
await notify_trade_closed({
    "instrument": "NSE:NIFTY 50",
    "side": "BUY",
    "quantity": 50,
    "entry_price": 19500.0,
    "exit_price": 19600.0,
    "pnl": 5000.0,
    "pnl_percent": 5.13,
    "duration_minutes": 45,
    "exit_reason": "TARGET",
    "broker": "zerodha"
})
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

```python
# app/core/config.py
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
- Retry logic for failed messages

## Security

- Bot token stored in environment variables
- Chat ID validation
- Rate limiting (Telegram API limits)
- No sensitive data in messages

## Usage Examples

### Manual P&L Update
```bash
curl -X POST "http://localhost:8000/api/v1/notifications/pnl-summary?force=true" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

### Get Ongoing Trades
```bash
curl -X POST "http://localhost:8000/api/v1/notifications/ongoing-trades" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

### Test Notification
```bash
curl -X POST "http://localhost:8000/api/v1/notifications/telegram/test?message=Hello" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

## Conclusion

Telegram integration provides:
- ✅ Real-time trade alerts
- ✅ P&L updates
- ✅ Ongoing trades summary
- ✅ Daily summaries
- ✅ Error notifications
- ✅ Easy monitoring on mobile

Perfect for staying updated on trading activities!
