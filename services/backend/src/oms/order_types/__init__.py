"""Order Type Handler registry -- Open/Closed extension point.

Register new order types using the ``@register_order_type`` decorator.
The OMS dispatches complex order requests to the appropriate handler.

Example::

    from .registry import OrderTypeHandler, register_order_type

    @register_order_type("bracket")
    class BracketOrderHandler(OrderTypeHandler):
        ...
"""

from .registry import (
    ORDER_TYPE_REGISTRY,
    OrderTypeHandler,
    get_order_type_handler,
    register_order_type,
)

__all__ = [
    "OrderTypeHandler",
    "ORDER_TYPE_REGISTRY",
    "register_order_type",
    "get_order_type_handler",
]
