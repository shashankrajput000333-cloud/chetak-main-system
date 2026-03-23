"""Verify no silent try/except:pass in main.py."""
from __future__ import annotations

import ast
import pathlib


def test_no_bare_except_pass_in_main():
    """All except blocks in main.py must have logging, not just pass/continue."""
    main_path = pathlib.Path(__file__).parent.parent / "src" / "main.py"
    source = main_path.read_text()
    tree = ast.parse(source)
    violations = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.body:
            body_stmts = [type(s).__name__ for s in node.body]
            if body_stmts == ["Pass"] or body_stmts == ["Continue"]:
                violations.append(f"line {node.lineno}: bare except with {body_stmts[0]}")
    assert violations == [], f"Silent degradation at: {violations}"
