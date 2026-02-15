"""Notification tasks -- Telegram bot, email SMTP, risk breach notifications.

Sends real-time alerts for:
- Trade signals and fills
- Risk breaches (daily loss limit, kill switch)
- System events (service down, reconciliation mismatches)
- Kill switch activation/deactivation
- High error rate
"""
from __future__ import annotations

import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import httpx

from ..celery_app import app
from ..config import WorkerConfig

logger = logging.getLogger(__name__)


def _get_config() -> WorkerConfig:
    return WorkerConfig()


# ---------------------------------------------------------------------------
# Telegram
# ---------------------------------------------------------------------------

_TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"


def _sync_send_telegram(message: str, chat_id: str = "", parse_mode: str = "HTML") -> dict:
    """Synchronously send a Telegram message via Bot API."""
    config = _get_config()
    token = config.telegram_bot_token
    target = chat_id or config.telegram_chat_id

    if not token or not target:
        logger.warning("Telegram not configured (missing bot_token or chat_id)")
        return {"status": "skipped", "reason": "not configured"}

    url = _TELEGRAM_API.format(token=token)
    payload = {
        "chat_id": target,
        "text": message,
        "parse_mode": parse_mode,
        "disable_web_page_preview": True,
    }

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(url, json=payload)
            data = resp.json()
            if data.get("ok"):
                logger.info("Telegram message sent to %s", target)
                return {"status": "sent", "message_id": data.get("result", {}).get("message_id")}
            else:
                logger.error("Telegram API error: %s", data.get("description", "unknown"))
                return {"status": "failed", "error": data.get("description")}
    except httpx.HTTPError as exc:
        logger.exception("Telegram HTTP error")
        return {"status": "failed", "error": str(exc)}


@app.task(name="worker.send_telegram", bind=True, max_retries=3, default_retry_delay=5)
def send_telegram(self, message: str, chat_id: str = "") -> dict:
    """Send a notification via Telegram bot with retry."""
    logger.info("Sending Telegram: %s...", message[:60])
    result = _sync_send_telegram(message, chat_id)
    if result.get("status") == "failed":
        self.retry(exc=Exception(result.get("error", "unknown")))
    return result


# ---------------------------------------------------------------------------
# Email via SMTP
# ---------------------------------------------------------------------------

def _sync_send_email(to: str, subject: str, body_html: str, body_text: str = "") -> dict:
    """Send email via SMTP with TLS."""
    config = _get_config()
    smtp_host = getattr(config, "smtp_host", "") or ""
    smtp_port = int(getattr(config, "smtp_port", 587) or 587)
    smtp_user = getattr(config, "smtp_username", "") or ""
    smtp_pass = getattr(config, "smtp_password", "") or ""
    smtp_from = getattr(config, "smtp_from_email", "") or smtp_user

    if not smtp_host or not smtp_user:
        logger.warning("SMTP not configured (missing smtp_host or smtp_username)")
        return {"status": "skipped", "reason": "SMTP not configured"}

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = smtp_from
    msg["To"] = to

    if body_text:
        msg.attach(MIMEText(body_text, "plain", "utf-8"))
    msg.attach(MIMEText(body_html, "html", "utf-8"))

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_from, [to], msg.as_string())
        logger.info("Email sent to %s: %s", to, subject)
        return {"status": "sent", "to": to, "subject": subject}
    except Exception as exc:
        logger.exception("SMTP send failed")
        return {"status": "failed", "error": str(exc)}


@app.task(name="worker.send_email", bind=True, max_retries=3, default_retry_delay=10)
def send_email(self, to: str, subject: str, body_html: str, body_text: str = "") -> dict:
    """Send an email notification via SMTP with retry."""
    logger.info("Sending email to %s: %s", to, subject)
    result = _sync_send_email(to, subject, body_html, body_text)
    if result.get("status") == "failed":
        self.retry(exc=Exception(result.get("error", "unknown")))
    return result


# ---------------------------------------------------------------------------
# Multi-channel dispatch
# ---------------------------------------------------------------------------

def _dispatch_all_channels(
    telegram_msg: str,
    email_subject: str,
    email_body: str,
    email_to: str = "",
) -> dict:
    """Fire notifications on all configured channels."""
    results: dict[str, str] = {}

    # Telegram
    tg_result = send_telegram.delay(telegram_msg)
    results["telegram"] = "dispatched"

    # Email
    config = _get_config()
    target_email = email_to or getattr(config, "alert_email_to", "")
    if target_email:
        send_email.delay(target_email, email_subject, email_body)
        results["email"] = "dispatched"
    else:
        results["email"] = "skipped"

    return results


# ---------------------------------------------------------------------------
# Risk alerts
# ---------------------------------------------------------------------------

@app.task(name="worker.alert_risk_breach")
def alert_risk_breach(strategy_id: str, breach_type: str, details: str) -> dict:
    """Send urgent risk breach alert via all configured channels."""
    logger.warning("RISK BREACH: %s - %s: %s", strategy_id, breach_type, details)

    tg_msg = (
        f"<b>RISK BREACH</b>\n\n"
        f"<b>Strategy:</b> {strategy_id}\n"
        f"<b>Type:</b> {breach_type}\n"
        f"<b>Details:</b> {details}\n\n"
        f"Kill switch may have been triggered. Check immediately."
    )
    email_body = (
        f"<h2>Risk Breach Alert</h2>"
        f"<p><strong>Strategy:</strong> {strategy_id}</p>"
        f"<p><strong>Type:</strong> {breach_type}</p>"
        f"<p><strong>Details:</strong> {details}</p>"
        f"<p><em>Kill switch may have been triggered. Check immediately.</em></p>"
    )
    channels = _dispatch_all_channels(
        tg_msg,
        f"[RISK BREACH] {breach_type} - {strategy_id}",
        email_body,
    )
    return {"status": "alerted", "strategy_id": strategy_id, "breach_type": breach_type, "channels": channels}


@app.task(name="worker.alert_kill_switch")
def alert_kill_switch(activated: bool = True, reason: str = "", triggered_by: str = "") -> dict:
    """Alert on kill switch activation or deactivation."""
    state = "ACTIVATED" if activated else "DEACTIVATED"
    logger.critical("KILL SWITCH %s: %s (by %s)", state, reason, triggered_by)

    tg_msg = (
        f"<b>KILL SWITCH {state}</b>\n\n"
        f"<b>Reason:</b> {reason}\n"
        f"<b>Triggered by:</b> {triggered_by}\n\n"
        f"All trading has been {'halted' if activated else 'resumed'}."
    )
    email_body = (
        f"<h2>Kill Switch {state}</h2>"
        f"<p><strong>Reason:</strong> {reason}</p>"
        f"<p><strong>Triggered by:</strong> {triggered_by}</p>"
        f"<p>All trading has been {'halted' if activated else 'resumed'}.</p>"
    )
    channels = _dispatch_all_channels(
        tg_msg,
        f"[KILL SWITCH {state}] {reason}",
        email_body,
    )
    return {"status": state.lower(), "reason": reason, "channels": channels}


@app.task(name="worker.alert_service_down")
def alert_service_down(service_name: str, details: str = "", since: str = "") -> dict:
    """Alert when a monitored service is detected as down."""
    logger.error("SERVICE DOWN: %s - %s (since %s)", service_name, details, since)

    tg_msg = (
        f"<b>SERVICE DOWN</b>\n\n"
        f"<b>Service:</b> {service_name}\n"
        f"<b>Details:</b> {details}\n"
        f"<b>Since:</b> {since or 'just now'}"
    )
    email_body = (
        f"<h2>Service Down Alert</h2>"
        f"<p><strong>Service:</strong> {service_name}</p>"
        f"<p><strong>Details:</strong> {details}</p>"
        f"<p><strong>Since:</strong> {since or 'just now'}</p>"
    )
    channels = _dispatch_all_channels(
        tg_msg,
        f"[SERVICE DOWN] {service_name}",
        email_body,
    )
    return {"status": "alerted", "service": service_name, "channels": channels}


@app.task(name="worker.alert_high_error_rate")
def alert_high_error_rate(service_name: str, error_rate_pct: float, threshold_pct: float = 5.0) -> dict:
    """Alert when error rate exceeds threshold."""
    logger.warning("HIGH ERROR RATE: %s at %.1f%% (threshold %.1f%%)", service_name, error_rate_pct, threshold_pct)

    tg_msg = (
        f"<b>HIGH ERROR RATE</b>\n\n"
        f"<b>Service:</b> {service_name}\n"
        f"<b>Error rate:</b> {error_rate_pct:.1f}%\n"
        f"<b>Threshold:</b> {threshold_pct:.1f}%"
    )
    email_body = (
        f"<h2>High Error Rate Alert</h2>"
        f"<p><strong>Service:</strong> {service_name}</p>"
        f"<p><strong>Error Rate:</strong> {error_rate_pct:.1f}%</p>"
        f"<p><strong>Threshold:</strong> {threshold_pct:.1f}%</p>"
    )
    channels = _dispatch_all_channels(
        tg_msg,
        f"[HIGH ERROR RATE] {service_name} at {error_rate_pct:.1f}%",
        email_body,
    )
    return {"status": "alerted", "service": service_name, "error_rate_pct": error_rate_pct, "channels": channels}


# ---------------------------------------------------------------------------
# Trade notifications
# ---------------------------------------------------------------------------

@app.task(name="worker.notify_fill")
def notify_fill(
    strategy_id: str, symbol: str, side: str, qty: int, price: float, order_id: str = ""
) -> dict:
    """Send fill notification via Telegram."""
    emoji = "BUY" if side.upper() == "BUY" else "SELL"
    msg = (
        f"<b>Fill</b>: {emoji} {qty} x <b>{symbol}</b> @ Rs.{price:.2f}\n"
        f"Strategy: {strategy_id}"
    )
    send_telegram.delay(msg)
    return {"status": "notified"}


@app.task(name="worker.notify_signal")
def notify_signal(
    strategy_id: str, symbol: str, signal_type: str, price: float, confidence: float
) -> dict:
    """Send signal notification via Telegram."""
    msg = (
        f"<b>Signal</b>: {signal_type.upper()} <b>{symbol}</b> @ Rs.{price:.2f}\n"
        f"Confidence: {confidence:.0%} | Strategy: {strategy_id}"
    )
    send_telegram.delay(msg)
    return {"status": "notified"}


# ---------------------------------------------------------------------------
# EOD Summary Report
# ---------------------------------------------------------------------------

@app.task(name="worker.send_eod_summary")
def send_eod_summary() -> dict:
    """Generate and send end-of-day trading summary."""
    import asyncio

    import asyncpg

    async def _build_report() -> str:
        config = _get_config()
        pool = await asyncpg.create_pool(config.database_url, min_size=1, max_size=2)
        try:
            async with pool.acquire() as conn:
                # Day's P&L
                pnl_row = await conn.fetchrow(
                    """SELECT COALESCE(SUM(
                        CASE WHEN side='SELL' THEN fill_price_paisa * quantity
                             ELSE -fill_price_paisa * quantity END
                    ), 0) / 100.0 AS day_pnl,
                    COUNT(DISTINCT order_id) AS trade_count
                    FROM fills WHERE timestamp::date = CURRENT_DATE"""
                )
                day_pnl = float(pnl_row["day_pnl"]) if pnl_row else 0.0
                trade_count = int(pnl_row["trade_count"]) if pnl_row else 0

                # Open positions
                open_pos = await conn.fetch(
                    """SELECT symbol, current_qty, avg_entry_price_paisa
                       FROM positions WHERE current_qty != 0"""
                )

                # Risk breaches today
                breaches = await conn.fetchval(
                    """SELECT COUNT(*) FROM audit_log
                       WHERE event_type LIKE 'risk%' AND created_at::date = CURRENT_DATE"""
                ) or 0

            lines = [
                "<b>EOD Trading Summary</b>",
                "",
                f"<b>Day P&L:</b> Rs.{day_pnl:,.2f}",
                f"<b>Trades:</b> {trade_count}",
                f"<b>Open Positions:</b> {len(open_pos)}",
            ]
            for pos in open_pos[:10]:
                lines.append(f"  - {pos['symbol']}: {pos['current_qty']} qty")
            if breaches:
                lines.append(f"\n<b>Risk Breaches:</b> {breaches}")
            return "\n".join(lines)
        finally:
            await pool.close()

    logger.info("Generating EOD summary...")
    report = asyncio.get_event_loop().run_until_complete(_build_report())
    send_telegram.delay(report)
    return {"status": "sent"}
