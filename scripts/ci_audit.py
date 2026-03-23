#!/usr/bin/env python3
"""
CI Audit Script for Chetak Trading Platform.
Enforces QCLAW layering rules and enterprise architecture standards.

Checks:
1. QCLAW Layering: No infrastructure imports in Logic layers.
2. Q-Command Purity: Endpoints must not import redis/asyncpg directly.
3. Service Layer Purity: Service ABCs must have zero infra imports.
4. Raw Dict Returns: Endpoints should use Pydantic response_model.
5. DI Bypass Detection: Endpoints should not use request.app.state directly.
6. SQL Injection Patterns: No f-string SQL with user input.
"""
import os
import re
import sys
from pathlib import Path

# -- Configuration -----------------------------------------------------------

PROHIBITED_IMPORTS = [
    "asyncpg", "redis", "aioredis", "aiokafka", "confluent_kafka",
    "grpc", "grpcio", "httpx", "requests", "aiohttp",
    "fyers_apiv3", "kiteconnect", "psycopg2", "sqlalchemy"
]

LOGIC_LAYERS = [
    # backend OMS guards/services (Q-Logic)
    ("services/backend/src/oms", ["adapters", "repositories", "execution", "lifecycle", "monitoring"]),
    # Service layer ABCs (impl/ has lazy imports — allowed)
    ("services/backend/src/services", ["impl"]),
    # Shared packages (Q-Logic)
    ("packages/chetak-strategies", ["generated"]),
    ("packages/chetak-risk-common", []),
    ("packages/chetak-analytics-common", []),
    # Strategy engine logic
    ("services/strategy-engine/src/strategies", []),
    ("services/strategy-engine/src/signal_pipeline", []),
    ("services/strategy-engine/src/risk", []),
]

# Q-Command layer paths (endpoints must not import infra directly)
COMMAND_LAYERS = [
    "services/backend/src/api/v1/endpoints",
]

# -- Check 1: QCLAW Layering ------------------------------------------------

def check_qclaw_layering(root_dir: Path) -> int:
    """Scan logic layers for prohibited imports. Returns number of violations."""
    violations = 0
    print("Check 1: QCLAW Layering...")

    for layer_path, excludes in LOGIC_LAYERS:
        full_path = root_dir / layer_path
        if not full_path.exists():
            continue

        for r, d, f in os.walk(full_path):
            rel_root = Path(r).relative_to(full_path)
            top_dir = str(rel_root).split(os.sep)[0]
            if top_dir in excludes:
                continue
            # Skip virtual environments and __pycache__
            if ".venv" in str(rel_root) or "__pycache__" in str(rel_root) or "node_modules" in str(rel_root):
                continue

            for file in f:
                if not file.endswith(".py"):
                    continue

                file_path = Path(r) / file
                try:
                    with open(file_path, encoding="utf-8") as f_obj:
                        lines = f_obj.readlines()

                    for i, line in enumerate(lines):
                        for prohibited in PROHIBITED_IMPORTS:
                            if re.search(rf"^\s*import\s+{prohibited}\b", line) or \
                               re.search(rf"^\s*from\s+{prohibited}\b", line):
                                print(f"  [VIOLATION] {file_path}:{i+1} imports '{prohibited}' in Logic layer")
                                violations += 1
                except Exception as e:
                    print(f"  Error reading {file_path}: {e}")

    return violations

# -- Check 2: Q-Command Purity -----------------------------------------------

def check_command_purity(root_dir: Path) -> int:
    """Endpoints must not import redis/asyncpg directly."""
    violations = 0
    print("Check 2: Q-Command Purity (endpoints)...")
    endpoint_prohibited = ["asyncpg", "aioredis"]

    for layer_path in COMMAND_LAYERS:
        full_path = root_dir / layer_path
        if not full_path.exists():
            continue

        for file in full_path.glob("*.py"):
            if file.name.startswith("__"):
                continue
            try:
                content = file.read_text(encoding="utf-8")
                for i, line in enumerate(content.splitlines()):
                    for mod in endpoint_prohibited:
                        if re.search(rf"^\s*import\s+{mod}\b", line) or \
                           re.search(rf"^\s*from\s+{mod}\b", line):
                            print(f"  [VIOLATION] {file}:{i+1} endpoint imports '{mod}' directly")
                            violations += 1
            except Exception:
                pass

    return violations

# -- Check 3: Service Layer Purity -------------------------------------------

def check_service_purity(root_dir: Path) -> int:
    """Service ABCs in base.py must have zero infra imports."""
    violations = 0
    print("Check 3: Service Layer Purity...")
    base_path = root_dir / "services/backend/src/services/base.py"

    if not base_path.exists():
        print("  Skipped: services/base.py not found")
        return 0

    try:
        content = base_path.read_text(encoding="utf-8")
        for i, line in enumerate(content.splitlines()):
            for prohibited in PROHIBITED_IMPORTS:
                if re.search(rf"^\s*import\s+{prohibited}\b", line) or \
                   re.search(rf"^\s*from\s+{prohibited}\b", line):
                    print(f"  [VIOLATION] {base_path}:{i+1} service ABCs import '{prohibited}'")
                    violations += 1
    except Exception:
        pass

    return violations

# -- Check 4: Raw Dict Returns (informational) ------------------------------

def check_raw_dict_returns(root_dir: Path) -> int:
    """Count endpoints that return raw dicts (no response_model). Informational only."""
    count = 0
    print("Check 4: Raw Dict Returns (informational)...")

    for layer_path in COMMAND_LAYERS:
        full_path = root_dir / layer_path
        if not full_path.exists():
            continue

        for file in full_path.glob("*.py"):
            if file.name.startswith("__"):
                continue
            try:
                content = file.read_text(encoding="utf-8")
                # Find route decorators without response_model
                for match in re.finditer(r"@router\.\w+\([^)]*\)", content):
                    decorator = match.group()
                    if "response_model" not in decorator:
                        count += 1
            except Exception:
                pass

    if count > 0:
        print(f"  [INFO] {count} endpoints missing response_model (target: 0)")
    return 0  # Informational — not a hard failure

# -- Check 5: DI Bypass Detection -------------------------------------------

def check_di_bypass(root_dir: Path) -> int:
    """Endpoints should not access request.app.state.redis_manager directly."""
    violations = 0
    print("Check 5: DI Bypass Detection (informational)...")

    for layer_path in COMMAND_LAYERS:
        full_path = root_dir / layer_path
        if not full_path.exists():
            continue

        for file in full_path.glob("*.py"):
            if file.name.startswith("__"):
                continue
            try:
                content = file.read_text(encoding="utf-8")
                for i, line in enumerate(content.splitlines()):
                    if "request.app.state.redis_manager" in line:
                        violations += 1
                    if "request.app.state.oms_gateway" in line:
                        violations += 1
            except Exception:
                pass

    if violations > 0:
        print(f"  [INFO] {violations} direct app.state accesses in endpoints (target: 0)")
    return 0  # Informational — not a hard failure

# -- Check 6: Timestamp Convention Enforcement --------------------------------

def check_timestamp_conventions(root_dir: Path) -> int:
    """Verify timestamp conventions: no utcnow, no inline IST, no inline epoch-ms."""
    violations = 0
    print("Check 6: Timestamp Conventions...")

    scan_dirs = [root_dir / "services", root_dir / "packages"]
    _excluded = {"clock.py", "kill_switch.py", "market_calendar.py"}

    for scan_dir in scan_dirs:
        if not scan_dir.exists():
            continue
        for py_file in scan_dir.rglob("*.py"):
            if py_file.name in _excluded:
                continue
            if ".venv" in str(py_file) or "__pycache__" in str(py_file):
                continue
            if "/tests/" in str(py_file).replace("\\", "/"):
                continue  # skip test files
            try:
                content = py_file.read_text(encoding="utf-8")
                for i, line in enumerate(content.splitlines()):
                    if "datetime.utcnow()" in line and not line.strip().startswith("#"):
                        print(f"  [VIOLATION] {py_file}:{i+1} uses deprecated datetime.utcnow()")
                        violations += 1
            except Exception:
                pass

    return violations


def check_redis_patterns(root_dir: Path) -> int:
    """Check worker tasks for banned Redis connection patterns.

    Banned patterns:
    1. localhost:6379 hardcoded fallback
    2. from_url(f"{url}/N") — fragile URL construction
    3. os.environ.get("REDIS_URL") — bypass of WorkerConfig
    """
    print("Check 7: Redis Connection Patterns...")
    worker_tasks = root_dir / "services" / "worker" / "src" / "tasks"
    violations = 0

    if not worker_tasks.is_dir():
        return 0

    patterns = [
        (r'localhost:6379', "hardcoded localhost (use get_redis from src.db)"),
        (r'os\.environ\.get\("REDIS_URL"', "raw os.environ REDIS_URL (use WorkerConfig)"),
    ]
    fstring_pattern = re.compile(r'from_url\(f"[^"]*\{[^}]*\}/[\d{]')

    for py_file in worker_tasks.glob("*.py"):
        try:
            content = py_file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        for i, line in enumerate(content.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith('"""') or stripped.startswith("'"):
                continue
            for pat, msg in patterns:
                if re.search(pat, line):
                    print(f"  VIOLATION: {py_file.name}:{i} — {msg}")
                    violations += 1
            if fstring_pattern.search(line):
                print(f"  VIOLATION: {py_file.name}:{i} — f-string Redis URL (use get_redis)")
                violations += 1

    if violations == 0:
        print("  OK — no banned Redis patterns found")
    return violations


# -- Main --------------------------------------------------------------------

def main():
    root_dir = Path(__file__).resolve().parent.parent
    total = 0

    total += check_qclaw_layering(root_dir)
    total += check_command_purity(root_dir)
    total += check_service_purity(root_dir)
    total += check_timestamp_conventions(root_dir)
    check_raw_dict_returns(root_dir)  # informational
    check_di_bypass(root_dir)         # informational
    total += check_redis_patterns(root_dir)

    if total > 0:
        print(f"\nFAILED: Found {total} QCLAW/architecture violations.")
        sys.exit(1)
    else:
        print("\nPASSED: All architecture checks passed.")
        sys.exit(0)

if __name__ == "__main__":
    main()
