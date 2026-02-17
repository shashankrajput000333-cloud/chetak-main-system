"""Kafka producer for Backend (Pod 5).

Re-exports ``KafkaProducerManager`` from the shared ``chetak-infra-common``
package as ``KafkaClient`` for backward compatibility.
"""
from __future__ import annotations

from chetak_infra_common import KafkaProducerManager as KafkaClient

__all__ = ["KafkaClient"]
