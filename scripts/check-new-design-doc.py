"""Hook: Block new .md files in docs/design/ (doc sprawl guard).

Checks CLAUDE_TOOL_INPUT for Write operations targeting docs/design/*.md.
Allows all other paths. Exit 0 = allow, exit 1 = block.
"""
import json
import os
import sys


def main() -> int:
    raw = os.environ.get("CLAUDE_TOOL_INPUT", "")
    if not raw:
        return 0

    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return 0

    file_path = data.get("file_path", "")
    if not file_path:
        return 0

    # Normalize path separators
    normalized = file_path.replace("\\", "/")

    # Block new .md files in docs/design/ only
    if "/docs/design/" in normalized and normalized.endswith(".md"):
        # Check if file already exists (edits to existing files are OK)
        if not os.path.exists(file_path):
            print(f"BLOCKED: Do not create new .md files in docs/design/. Update existing docs instead.", file=sys.stderr)
            return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
