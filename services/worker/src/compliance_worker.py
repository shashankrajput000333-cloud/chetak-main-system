"""Compliance Worker Service Entry Point."""

import asyncio
import logging
import os
import signal
from typing import Any

from sqlalchemy.ext.asyncio import create_async_engine

from compliance.otr_calculator import OTRCalculator

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("compliance-worker")


async def main() -> None:
    """Run the compliance worker."""
    database_url = os.getenv("WORKER_DATABASE_URL", "")
    
    if not database_url:
        logger.error("WORKER_DATABASE_URL environment variable not set")
        return

    logger.info("Starting Compliance Worker...")
    
    # Initialize DB
    db_engine = create_async_engine(database_url, echo=False)
    
    # Initialize Services
    otr_calc = OTRCalculator(db_engine)
    
    # Handle shutdown signals
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()
    
    def signal_handler() -> None:
        logger.info("Shutdown signal received")
        stop_event.set()
        
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, signal_handler)
    
    # Start tasks
    worker_task = asyncio.create_task(otr_calc.run_loop())
    
    try:
        # Wait for stop signal
        await stop_event.wait()
    finally:
        logger.info("Shutting down...")
        worker_task.cancel()
        try:
            await worker_task
        except asyncio.CancelledError:
            pass
        await db_engine.dispose()
        logger.info("Shutdown complete")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except Exception as e:
        logger.critical("Fatal error", exc_info=True)
