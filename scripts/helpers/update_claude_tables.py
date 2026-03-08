"""Update CLAUDE.md tables with auto-generated values.

Replaces the "Test Count Baseline" table in CLAUDE.md with fresh data.
Usage:
  python scripts/helpers/update_claude_tables.py --check   # Exit 1 if stale
  python scripts/helpers/update_claude_tables.py --update  # Write in-place
  python scripts/helpers/update_claude_tables.py --diff    # Show changes only
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CLAUDE_MD = REPO_ROOT / "CLAUDE.md"


def find_table_block(text: str, header_pattern: str) -> tuple[int, int] | None:
    """Find start and end offsets of a markdown table after a header.

    Returns (start_of_header_line, end_of_table) character offsets.
    """
    lines = text.splitlines(keepends=True)
    in_table = False
    start = None
    end = None

    for i, line in enumerate(lines):
        if re.search(header_pattern, line):
            start = sum(len(lines[j]) for j in range(i))
            continue
        if start is not None and not in_table:
            # Look for table start (| header |)
            if line.strip().startswith('|'):
                in_table = True
            elif line.strip() and not line.strip().startswith('|'):
                # Non-table content after header = no table found
                start = None
                continue
        if in_table:
            if not line.strip().startswith('|') and line.strip() != '':
                end = sum(len(lines[j]) for j in range(i))
                break
            elif not line.strip():
                end = sum(len(lines[j]) for j in range(i))
                break

    if start is not None and end is None:
        end = len(text)

    return (start, end) if start is not None else None


def replace_table(text: str, header_pattern: str, new_table: str) -> str:
    """Replace the table block after the given header pattern."""
    block = find_table_block(text, header_pattern)
    if block is None:
        print(f"WARNING: Could not find table for pattern: {header_pattern}", file=sys.stderr)
        return text

    start, end = block
    # Find where the actual table rows begin (after the header line)
    lines = text[start:end].splitlines(keepends=True)
    header_end = start
    for line in lines:
        header_end += len(line)
        if line.strip().startswith('|'):
            header_end -= len(line)
            break

    return text[:header_end] + new_table + "\n" + text[end:]


def run_check(new_table: str) -> bool:
    """Return True if CLAUDE.md test count table matches new_table."""
    current = CLAUDE_MD.read_text()
    block = find_table_block(current, r"## Test Count Baseline")
    if block is None:
        return False

    start, end = block
    current_block = current[start:end]
    # Extract just the table lines
    current_table_lines = [l for l in current_block.splitlines() if l.strip().startswith('|')]
    new_table_lines = [l for l in new_table.splitlines() if l.strip().startswith('|')]

    return current_table_lines == new_table_lines


def show_diff(new_table: str) -> None:
    """Show differences between current and new table."""
    current = CLAUDE_MD.read_text()
    block = find_table_block(current, r"## Test Count Baseline")
    if block is None:
        print("Could not find Test Count Baseline table in CLAUDE.md")
        return

    start, end = block
    current_block = current[start:end]
    current_table = [l for l in current_block.splitlines() if l.strip().startswith('|')]
    new_table_lines = [l for l in new_table.splitlines() if l.strip().startswith('|')]

    # Skip header and separator rows
    for i, (old, new) in enumerate(zip(current_table[2:], new_table_lines[2:], strict=False)):
        if old.strip() != new.strip():
            print(f"  DIFF row {i+1}:")
            print(f"    OLD: {old.strip()}")
            print(f"    NEW: {new.strip()}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/helpers/update_claude_tables.py [--check|--update|--diff]")
        sys.exit(1)

    mode = sys.argv[1]

    # Read new table from stdin (piped from collect_test_counts.py --table)
    new_table = sys.stdin.read().strip()
    if not new_table:
        print("ERROR: No table data on stdin. Pipe from collect_test_counts.py --table")
        sys.exit(1)

    if mode == "--check":
        if run_check(new_table):
            print("CLAUDE.md Test Count Baseline is up to date.")
            sys.exit(0)
        else:
            print("CLAUDE.md Test Count Baseline is STALE. Run with --update to fix.")
            show_diff(new_table)
            sys.exit(1)

    elif mode == "--update":
        text = CLAUDE_MD.read_text()
        updated = replace_table(text, r"## Test Count Baseline", new_table)
        CLAUDE_MD.write_text(updated)
        print("Updated CLAUDE.md Test Count Baseline table.")

    elif mode == "--diff":
        show_diff(new_table)

    else:
        print(f"Unknown mode: {mode}")
        sys.exit(1)
