#!/usr/bin/env python3
"""
CI Audit Script for Chetak Trading Platform.
Enforces QCLAW layering rules and other static checks.

Checks:
1. QCLAW Layering: No infrastructure imports in Logic layers.
"""
import os
import sys
import re
from pathlib import Path

# -- Configuration -----------------------------------------------------------

PROHIBITED_IMPORTS = [
    "asyncpg", "redis", "aioredis", "aiokafka", "confluent_kafka",
    "grpc", "grpcio", "httpx", "requests", "aiohttp",
    "fyers_apiv3", "kiteconnect", "psycopg2", "sqlalchemy"
]

LOGIC_LAYERS = [
    # backend OMS specific subdirs only? 
    # The rule says: services/backend/src/oms/ (exclude adapters/, repositories/)
    ("services/backend/src/oms", ["adapters", "repositories", "execution"]),
    ("packages/chetak-strategies", ["generated"]),
    ("packages/chetak-risk-common", []),
    ("services/strategy-engine/src/strategies", []),
    ("services/strategy-engine/src/signal_pipeline", []),
    ("services/strategy-engine/src/risk", []),
]

# -- Logic -------------------------------------------------------------------

def check_qclaw_layering(root_dir: Path) -> int:
    """Scan logic layers for prohibited imports. Returns number of violations."""
    violations = 0
    print(f"Scanning for QCLAW violations (Prohibited: {', '.join(PROHIBITED_IMPORTS)})...")

    for layer_path, excludes in LOGIC_LAYERS:
        full_path = root_dir / layer_path
        if not full_path.exists():
            print(f"Warning: Logic layer path not found: {full_path}")
            continue

        for r, d, f in os.walk(full_path):
            rel_root = Path(r).relative_to(full_path)
            # Skip excluded subdirectories at the top level of the layer
            if str(rel_root).split(os.sep)[0] in excludes:
                continue
            
            for file in f:
                if not file.endswith(".py"):
                    continue
                
                # Check for "infrastructure" string in filename if you want, but import checking is better
                file_path = Path(r) / file
                try:
                    with open(file_path, "r", encoding="utf-8") as f_obj:
                        lines = f_obj.readlines()
                    
                    for i, line in enumerate(lines):
                        # Simple regex for "import X" or "from X import Y"
                        # This catches "import redis" or "from redis import Redis"
                        # It acts on the module name.
                        for prohibited in PROHIBITED_IMPORTS:
                            # Strict regex: 
                            # ^\s*import\s+redis
                            # ^\s*from\s+redis\b
                            if re.search(rf"^\s*import\s+{prohibited}\b", line) or \
                               re.search(rf"^\s*from\s+{prohibited}\b", line):
                                print(f"[VIOLATION] {file_path}:{i+1} imports '{prohibited}' inside Logic layer")
                                violations += 1
                except Exception as e:
                    print(f"Error reading {file_path}: {e}")

    return violations

def main():
    root_dir = Path(__file__).resolve().parent.parent
    violations = check_qclaw_layering(root_dir)
    
    if violations > 0:
        print(f"\nFAILED: Found {violations} QCLAW layering violations.")
        sys.exit(1)
    else:
        print("\nPASSED: No QCLAW violations found.")
        sys.exit(0)

if __name__ == "__main__":
    main()
