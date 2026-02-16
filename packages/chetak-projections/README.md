# Chetak Projections

CQRS read model projections for Chetak Trading Platform.

## Overview

This package is responsible for the **Query** side of CQRS. It consumes events from Kafka and updates optimized read models (projections) in Redis and TimescaleDB.

## Components

### Projections
1.  **PositionView** (Redis): Real-time view of current positions.
2.  **OrderBookView** (Redis): Real-time view of open orders.
3.  **PnLView** (TimescaleDB): Historical record of realized P&L.

### Consumer
- **EventConsumer**: Consumes events from `trading.events.*` topics and orchestrates projection updates.

## Usage

```python
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
import redis.asyncio as redis
from chetak_projections import EventConsumer

async def main():
    # Infrastructure connections
    redis_client = redis.Redis.from_url("redis://localhost:6379/5")
    db_engine = create_async_engine("postgresql+asyncpg://user:pass@localhost/db")
    
    # Start consumer
    consumer = EventConsumer(
        bootstrap_servers="localhost:9092",
        group_id="projection_worker_group",
        redis_client=redis_client,
        db_engine=db_engine
    )
    
    await consumer.start()
    
    # ... run forever ...

if __name__ == "__main__":
    asyncio.run(main())
```

## Dependencies
- `chetak-events`: Event definitions
- `redis`: Fast read model storage
- `sqlalchemy[asyncio]`: Persistent read model storage
- `aiokafka`: Event consumption
