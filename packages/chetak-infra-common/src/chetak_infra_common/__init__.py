"""chetak-infra-common -- shared infrastructure for all Chetak services."""
from __future__ import annotations

from .kafka_producer import KafkaProducerManager
from .redis_manager import RedisManager
from .identity_service import IdentityService, BrokerSession
from .instrument_sync import InstrumentSyncer, Instrument
from .kafka_config import make_producer_config, make_consumer_config, TopicClass
from .precision import to_money, safe_divide, pnl_diff, bps, ZERO, MONEY_QUANT

__all__ = [
    "RedisManager",
    "KafkaProducerManager",
    "IdentityService",
    "BrokerSession",
    "InstrumentSyncer",
    "Instrument",
    "make_producer_config",
    "make_consumer_config",
    "TopicClass",
    "to_money",
    "safe_divide",
    "pnl_diff",
    "bps",
    "ZERO",
    "MONEY_QUANT",
]
