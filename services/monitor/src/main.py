from __future__ import annotations

import asyncio
import logging
import signal
import sys

from src.config import Settings
from src.event_router import EventRouter
from src.protocols import Event, StateStore
from src.sinks.cli_sink import CliSink
from src.sinks.telegram_sink import TelegramSink
from src.sources.api_reporter import ApiReporter
from src.sources.metrics_scraper import MetricsScraper
from src.sources.redis_subscriber import RedisSubscriber
from src.sources.redis_watcher import RedisWatcher

logger = logging.getLogger("hawkeye")


def _configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s %(name)s  %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
    )


async def main() -> None:
    _configure_logging()
    settings = Settings()

    if settings.engine_order_transport == "stream":
        logger.warning(
            "engine_order_transport=stream — Redis pub/sub subscriber may miss orders"
        )

    # -- State store --------------------------------------------------------
    try:
        state = await StateStore.from_redis(settings.redis_url, db=0)
        logger.info("StateStore backed by Redis")
    except Exception:
        logger.warning("Redis unavailable — using in-memory state store")
        state = StateStore.in_memory()

    # -- Event queue --------------------------------------------------------
    queue: asyncio.Queue[Event] = asyncio.Queue()

    # -- Sinks --------------------------------------------------------------
    sinks: list[CliSink | TelegramSink] = [CliSink()]
    telegram: TelegramSink | None = None

    if (
        settings.monitor_telegram_enabled
        and settings.telegram_bot_token
    ):
        telegram = TelegramSink(
            bot_token=settings.telegram_bot_token,
            chat_id=settings.telegram_chat_id,
            rate_limit=settings.monitor_telegram_rate_limit,
            digest_interval=float(settings.monitor_telegram_digest_interval),
        )
        await telegram.start()
        sinks.append(telegram)
        logger.info("Telegram sink enabled")

    router = EventRouter(sinks=sinks)

    # -- Sources ------------------------------------------------------------
    redis_sub = RedisSubscriber(settings.redis_url)
    redis_watcher = RedisWatcher(
        settings.redis_url,
        state,
        poll_interval=float(settings.monitor_regime_poll_interval),
    )
    api_reporter = ApiReporter(
        forge_url=settings.forge_url,
        scout_url=settings.scout_url,
        brain_url=settings.brain_url,
        api_user=settings.monitor_api_user,
        api_password=settings.monitor_api_password,
        portfolio_interval=float(settings.monitor_portfolio_interval),
        dashboard_interval=float(settings.monitor_dashboard_interval),
        top_strategies=settings.monitor_top_strategies,
        show_positions=settings.monitor_show_positions,
    )
    metrics_scraper = MetricsScraper(
        settings.brain_url,
        state,
        poll_interval=float(settings.monitor_metrics_poll_interval),
    )

    # Wire accumulator
    if telegram is not None:
        api_reporter.set_accumulator(telegram.accumulator)

    # Start sources
    await redis_sub.start(queue)
    await redis_watcher.start(queue)
    await api_reporter.start(queue)
    await metrics_scraper.start(queue)

    logger.info(
        "Hawkeye monitor started — watching 10 channels, "
        "12 Redis keys, polling 15 APIs (27 event types)"
    )

    # Send online message
    if telegram is not None:
        await telegram.send_notification("_Hawkeye monitor online_")

    # -- Signal handling ----------------------------------------------------
    stop_event = asyncio.Event()

    def _handle_signal() -> None:
        logger.info("Shutdown signal received")
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, _handle_signal)
        except NotImplementedError:
            # Windows does not support add_signal_handler
            pass

    # -- Run router until stop ----------------------------------------------
    router_task = asyncio.create_task(router.run(queue), name="event-router")

    await stop_event.wait()

    # -- Graceful shutdown --------------------------------------------------
    logger.info("Shutting down...")
    await redis_sub.stop()
    await redis_watcher.stop()
    await api_reporter.stop()
    await metrics_scraper.stop()

    # Sentinel to stop router
    await queue.put(None)  # type: ignore[arg-type]
    await router_task

    # Close sinks
    for sink in sinks:
        await sink.close()

    await state.close()
    logger.info("Hawkeye monitor stopped")


if __name__ == "__main__":
    asyncio.run(main())
