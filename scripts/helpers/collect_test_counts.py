"""Collect test counts from all Chetak test suites via pytest --collect-only.

Outputs JSON: {"backend": 424, "strategy-engine": 418, ...}
Usage: python scripts/helpers/collect_test_counts.py [--json | --table]
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

# All 16 test suites matching CLAUDE.md "Test Count Baseline"
SUITES: list[dict[str, str]] = [
    {"name": "Backend (forge)",       "path": "services/backend",            "cmd": "pytest tests/ --collect-only -q"},
    {"name": "Strategy Engine (brain)","path": "services/strategy-engine",   "cmd": "pytest tests/ --collect-only -q"},
    {"name": "Feed Processor (scout)", "path": "services/feed-processor",    "cmd": "pytest tests/ --collect-only -q"},
    {"name": "Simulation (arena)",     "path": "services/simulation",        "cmd": "pytest tests/ --collect-only -q"},
    {"name": "Strategies",             "path": "packages/chetak-strategies", "cmd": "pytest tests/ --collect-only -q"},
    {"name": "Events",                 "path": "packages/chetak-events",     "cmd": "pytest tests/ --collect-only -q"},
    {"name": "Projections",            "path": "packages/chetak-projections","cmd": "pytest tests/ --collect-only -q"},
    {"name": "Risk Common",            "path": "packages/chetak-risk-common","cmd": "pytest tests/ --collect-only -q"},
    {"name": "Models",                 "path": "packages/chetak-models",     "cmd": "pytest tests/ --collect-only -q"},
    {"name": "Config Common",          "path": "packages/chetak-config-common","cmd": "pytest tests/ --collect-only -q"},
    {"name": "Infra Common",           "path": "packages/chetak-infra-common","cmd": "pytest tests/ --collect-only -q"},
    {"name": "Analytics Common",       "path": "packages/chetak-analytics-common","cmd": "pytest tests/ --collect-only -q"},
    {"name": "Features",               "path": "packages/chetak-features",   "cmd": "pytest tests/ --collect-only -q"},
    {"name": "Broker Common",          "path": "packages/chetak-broker-common","cmd": "pytest tests/ --collect-only -q"},
    {"name": "Worker (rider)",         "path": "services/worker",            "cmd": "pytest tests/ --collect-only -q"},
    {"name": "Frontend (visor)",       "path": "services/frontend",          "cmd": "npm test -- --run 2>&1 | tail -5"},
]


def collect_pytest_count(suite_path: Path, cmd: str) -> int | None:
    """Run pytest --collect-only and extract test count."""
    try:
        result = subprocess.run(
            cmd, shell=True, cwd=suite_path,
            capture_output=True, text=True, timeout=60,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, check=False,
        )
        output = result.stdout + result.stderr
        # pytest output: "424 tests collected" or "424 tests collected in 1.23s"
        for line in output.splitlines():
            line = line.strip()
            if "test" in line and "collect" in line:
                # Extract first number
                for word in line.split():
                    if word.isdigit():
                        return int(word)
            # vitest output: "Tests  467 passed"
            if "Tests" in line and "passed" in line:
                for word in line.split():
                    if word.isdigit():
                        return int(word)
        return None
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return None


def collect_all() -> dict[str, int | None]:
    """Collect counts from all suites."""
    results = {}
    for suite in SUITES:
        suite_path = REPO_ROOT / suite["path"]
        if not suite_path.exists():
            results[suite["name"]] = None
            continue
        count = collect_pytest_count(suite_path, suite["cmd"])
        results[suite["name"]] = count
    return results


def format_table(results: dict[str, int | None]) -> str:
    """Format as markdown table matching CLAUDE.md format."""
    lines = [
        "| Suite | Expected | Command |",
        "|-------|----------|---------|",
    ]
    total = 0
    for suite in SUITES:
        count = results.get(suite["name"])
        count_str = str(count) if count is not None else "?"
        if count:
            total += count
        cmd = f'`cd {suite["path"]} && {suite["cmd"].replace(" --collect-only -q", " -v")}`'
        if "npm" in suite["cmd"]:
            cmd = f'`cd {suite["path"]} && npm test`'
        lines.append(f"| {suite['name']} | {count_str} | {cmd} |")
    lines.append(f"| **Total** | **{total}** | |")
    return "\n".join(lines)


if __name__ == "__main__":
    mode = "--json"
    if len(sys.argv) > 1:
        mode = sys.argv[1]

    results = collect_all()

    if mode == "--table":
        print(format_table(results))
    else:
        # JSON output
        print(json.dumps(results, indent=2))
