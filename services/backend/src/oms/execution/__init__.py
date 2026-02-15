"""Broker Execution Adapter layer -- Open/Closed extension point.

Register new broker execution adapters using the ``@register_execution_adapter``
decorator.  The ``EXECUTION_REGISTRY`` maps broker names to their adapter classes.

Example::

    from .base import BrokerExecutionBase, register_execution_adapter

    @register_execution_adapter("fyers")
    class FyersExecution(BrokerExecutionBase):
        ...
"""

from .base import (
    EXECUTION_REGISTRY,
    BrokerExecutionBase,
    get_execution_adapter,
    register_execution_adapter,
)

__all__ = [
    "BrokerExecutionBase",
    "EXECUTION_REGISTRY",
    "register_execution_adapter",
    "get_execution_adapter",
]
