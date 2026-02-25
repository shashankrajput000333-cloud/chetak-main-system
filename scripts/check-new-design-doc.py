"""PreToolUse hook: blocks creation of new docs in docs/design/.

Exit 0 = allow, Exit 1 = block.
Reads CLAUDE_TOOL_INPUT env var (JSON with file_path key).
"""
from __future__ import annotations

import json
import os
import sys


def main() -> None:
    raw = os.environ.get("CLAUDE_TOOL_INPUT", "")
    if not raw.startswith("{"):
        sys.exit(0)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        sys.exit(0)

    fp = data.get("file_path", "")
    # Normalize to forward slashes
    fp = fp.replace("\\", "/")

    # Only block NEW files in docs/design/
    if "docs/design/" in fp and fp.endswith(".md"):
        if not os.path.exists(data.get("file_path", "")):
            print(
                "BLOCKED: Do not create new docs in docs/design/. "
                "Update TECHNICAL_SPEC.md or DATA_FLOWS.md instead. "
                "Use docs/adr/ for decisions, docs/enhancements/ for proposals."
            )
            sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
