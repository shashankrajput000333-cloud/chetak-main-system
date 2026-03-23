"""Verify no stray os.environ.get in main.py."""
from __future__ import annotations

import ast
import pathlib


def test_no_raw_environ_get_in_main():
    """main.py must use BackendConfig, not os.environ.get()."""
    main_path = pathlib.Path(__file__).parent.parent / "src" / "main.py"
    source = main_path.read_text()
    tree = ast.parse(source)
    violations = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "get"
            and isinstance(node.func.value, ast.Attribute)
            and node.func.value.attr == "environ"
        ):
            violations.append(f"line {node.lineno}")
    assert violations == [], f"os.environ.get() found at: {violations}"
