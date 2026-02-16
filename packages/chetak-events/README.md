# Chetak Events Package

Event sourcing schemas and utilities for the Chetak Trading Platform.

## Overview

This package provides:
- **Protobuf Event Schemas**: Compact, versioned event definitions
- **Base Event Classes**: Abstract base classes for all events
- **Event Publisher**: Kafka event publishing utilities
- **Event Serialization**: Protobuf serialization/deserialization

## Event Topics

| Topic | Events | Retention |
|-------|--------|-----------|
| `trading.events.orders` | OrderPlaced, OrderFilled, OrderCancelled, OrderRejected | 90 days |
| `trading.events.positions` | PositionUpdated, PositionClosed | 90 days |
| `trading.events.signals` | SignalGenerated, StrategyDeployed, StrategyStopped | 90 days |
| `trading.events.risk` | RiskCheckExecuted, KillSwitchActivated, ComplianceViolation | 90 days |

## Installation

```bash
# Install package
pip install -e .

# Compile Protobuf schemas
protoc --python_out=src/chetak_events/generated proto/*.proto
```

## Usage

```python
from chetak_events import OrderPlacedEvent
from chetak_events.publisher import EventPublisher

# Create event
event = OrderPlacedEvent(
    event_id="evt_001",
    order_id="ord_001",
    algo_id="SEBI_APPROVED_001",
    symbol="NSE:NIFTY 50",
    side="BUY",
    quantity=50,
    price=21500.00,
    timestamp=int(time.time() * 1000),
    user_id="user_001"
)

# Publish to Kafka
publisher = EventPublisher("localhost:9092")
await publisher.publish(event)
```

## SEBI Compliance

All order events include `algo_id` field for SEBI compliance (April 2026 regulations).

## Architecture

Part of the QCLAW (Quantitative Command-Logic-Adapter-Worker) architecture:
- **Q-Adapter Layer**: Event publishing
- **Q-Worker Layer**: Event consumption and projection updates
