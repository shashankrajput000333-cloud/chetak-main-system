"""Risk management: PreTradeValidator, RealTimeMonitor, KillSwitch, VolatilitySurface."""

__all__ = ["VolatilitySurface"]


def __getattr__(name: str):
    """Lazy-load VolatilitySurface to avoid hard dependency on scipy."""
    if name == "VolatilitySurface":
        from .iv_surface import VolatilitySurface as _VolatilitySurface
        globals()["VolatilitySurface"] = _VolatilitySurface
        return _VolatilitySurface
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
