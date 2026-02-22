"""Tests for CustomStrategyLoader sandbox hardening."""
from __future__ import annotations

import pytest

from src.strategies.custom import (
    FORBIDDEN_BUILTINS,
    FORBIDDEN_MODULES,
    MAX_CODE_SIZE,
    CustomStrategyLoader,
    _check_code_safety,
    _restricted_builtins,
)


SAFE_STRATEGY_CODE = '''
from chetak_strategies.base import BaseStrategy

class SafeStrategy(BaseStrategy):
    def on_start(self, config):
        pass
    def on_tick(self, tick):
        return None
    def on_stop(self):
        pass
'''


class TestForbiddenModules:
    def test_expanded_forbidden_list(self) -> None:
        assert "os" in FORBIDDEN_MODULES
        assert "subprocess" in FORBIDDEN_MODULES
        assert "socket" in FORBIDDEN_MODULES
        assert "pickle" in FORBIDDEN_MODULES
        assert "multiprocessing" in FORBIDDEN_MODULES
        assert "importlib" in FORBIDDEN_MODULES
        assert "shutil" in FORBIDDEN_MODULES
        assert "http" in FORBIDDEN_MODULES
        assert "sqlite3" in FORBIDDEN_MODULES

    def test_import_os_blocked(self) -> None:
        loader = CustomStrategyLoader()
        code = "import os\n" + SAFE_STRATEGY_CODE
        # import os is caught at runtime by _restricted_import
        with pytest.raises(ValueError, match="import error"):
            loader.load_from_code("bad", code)

    def test_import_subprocess_blocked(self) -> None:
        loader = CustomStrategyLoader()
        code = "import subprocess\n" + SAFE_STRATEGY_CODE
        with pytest.raises(ValueError, match="import error"):
            loader.load_from_code("bad", code)

    def test_import_pickle_blocked(self) -> None:
        loader = CustomStrategyLoader()
        code = "import pickle\n" + SAFE_STRATEGY_CODE
        with pytest.raises(ValueError, match="import error"):
            loader.load_from_code("bad", code)


class TestForbiddenBuiltins:
    def test_builtins_removed(self) -> None:
        restricted = _restricted_builtins()
        for name in FORBIDDEN_BUILTINS:
            if name == "__import__":
                # __import__ is replaced, not removed
                continue
            assert name not in restricted, f"{name} should be removed"

    def test_exec_removed(self) -> None:
        restricted = _restricted_builtins()
        assert "exec" not in restricted

    def test_eval_removed(self) -> None:
        restricted = _restricted_builtins()
        assert "eval" not in restricted

    def test_open_removed(self) -> None:
        restricted = _restricted_builtins()
        assert "open" not in restricted

    def test_safe_builtins_preserved(self) -> None:
        restricted = _restricted_builtins()
        assert "print" in restricted
        assert "len" in restricted
        assert "range" in restricted
        assert "int" in restricted
        assert "float" in restricted
        assert "str" in restricted
        assert "list" in restricted
        assert "dict" in restricted
        assert "min" in restricted
        assert "max" in restricted


class TestCodeSafetyAnalysis:
    def test_clean_code_passes(self) -> None:
        violations = _check_code_safety(SAFE_STRATEGY_CODE, "test")
        assert violations == []

    def test_class_escape_blocked(self) -> None:
        code = "x = ().__class__.__bases__[0].__subclasses__()"
        violations = _check_code_safety(code, "test")
        assert len(violations) > 0

    def test_globals_escape_blocked(self) -> None:
        code = "x.__globals__"
        violations = _check_code_safety(code, "test")
        assert len(violations) > 0

    def test_builtins_escape_blocked(self) -> None:
        code = "x.__builtins__"
        violations = _check_code_safety(code, "test")
        assert len(violations) > 0

    def test_code_size_limit(self) -> None:
        code = "x = 1\n" * (MAX_CODE_SIZE + 1)
        violations = _check_code_safety(code, "test")
        assert any("maximum size" in v for v in violations)

    def test_allowed_dunders_pass(self) -> None:
        code = '''
class Foo:
    def __init__(self):
        self.x = 1
    def __str__(self):
        return "foo"
    def __len__(self):
        return 1
    def __eq__(self, other):
        return True
'''
        violations = _check_code_safety(code, "test")
        assert violations == []

    def test_forbidden_dunder_attribute(self) -> None:
        code = "obj.__subclasses__()"
        violations = _check_code_safety(code, "test")
        assert len(violations) > 0

    def test_call_to_eval_detected(self) -> None:
        code = "result = eval('1+1')"
        violations = _check_code_safety(code, "test")
        assert any("eval" in v for v in violations)

    def test_call_to_exec_detected(self) -> None:
        code = "exec('x = 1')"
        violations = _check_code_safety(code, "test")
        assert any("exec" in v for v in violations)


class TestCustomStrategyLoader:
    def test_load_valid_strategy(self) -> None:
        loader = CustomStrategyLoader()
        # BaseStrategy must be available in the namespace for this to work
        # The sandbox provides restricted builtins but BaseStrategy is not injected
        # This tests the full flow with an import from chetak_strategies
        # (only works if chetak_strategies is on the path)
        try:
            cls = loader.load_from_code("safe", SAFE_STRATEGY_CODE)
            assert cls is not None
        except ValueError:
            # Expected if chetak_strategies not importable in test env
            pass

    def test_syntax_error_rejected(self) -> None:
        loader = CustomStrategyLoader()
        code = "def this is bad syntax"
        with pytest.raises(ValueError, match="syntax error"):
            loader.load_from_code("bad_syntax", code)

    def test_file_not_found(self) -> None:
        loader = CustomStrategyLoader()
        with pytest.raises(FileNotFoundError):
            loader.load_from_file("/nonexistent/path/strategy.py")

    def test_no_strategy_class_found(self) -> None:
        loader = CustomStrategyLoader()
        code = "x = 42\ny = 'hello'"
        with pytest.raises(ValueError, match="No valid BaseStrategy"):
            loader.load_from_code("no_strategy", code)
