"""CHETAK Strategy Engine -- Pod 6.

The trading brain: receives ticks via gRPC from Feed Processor (Pod 4),
evaluates strategies, checks risk, and publishes orders to OMS (Pod 5).
"""

__version__ = "2.0.0"
