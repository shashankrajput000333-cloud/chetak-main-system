from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Hawkeye monitor configuration — all from environment variables."""

    # Required
    redis_url: str = "redis://pulse:6379"
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # Auth for forge API
    monitor_api_user: str = "admin"
    monitor_api_password: str = "admin123"

    # Poll intervals (seconds)
    monitor_poll_interval: int = 300
    monitor_regime_poll_interval: int = 5
    monitor_portfolio_interval: int = 60
    monitor_dashboard_interval: int = 300
    monitor_telegram_digest_interval: int = 900
    monitor_metrics_poll_interval: int = 5

    # Display
    monitor_top_strategies: int = 5
    monitor_show_positions: bool = True

    # Rate limiting
    monitor_telegram_rate_limit: int = 20
    monitor_telegram_enabled: bool = True

    # Service URLs
    scout_url: str = "http://scout:8001"
    brain_url: str = "http://brain:8002"
    forge_url: str = "http://forge:8000"

    # Transport awareness
    engine_order_transport: str = ""
