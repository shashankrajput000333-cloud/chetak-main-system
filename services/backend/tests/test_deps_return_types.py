"""Verify DI layer returns ABC types, not concrete Pg implementations."""
from __future__ import annotations

import inspect
from typing import get_type_hints

from src.api import deps
from src.repositories import base as repo_base


def test_all_repo_factories_return_abc_types():
    """Every get_*_repo function must have a return type that is an ABC from base.py."""
    abc_classes = {
        name: cls for name, cls in inspect.getmembers(repo_base, inspect.isclass)
        if hasattr(cls, "__abstractmethods__")
    }
    abc_names = set(abc_classes.keys())

    factory_funcs = [
        name for name in dir(deps)
        if name.startswith("get_") and name.endswith("_repo") and callable(getattr(deps, name))
    ]

    for func_name in factory_funcs:
        func = getattr(deps, func_name)
        hints = get_type_hints(func)
        return_type = hints.get("return")
        assert return_type is not None, f"{func_name} has no return type annotation"
        assert return_type.__name__ in abc_names, (
            f"{func_name} returns {return_type.__name__}, expected an ABC from repositories.base"
        )
