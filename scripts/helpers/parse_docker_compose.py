"""Parse docker-compose.yml for service names, ports, and codenames.

Outputs JSON mapping. No external dependencies (uses regex, not pyyaml).
Usage: python scripts/helpers/parse_docker_compose.py [--json | --table]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
COMPOSE_FILE = REPO_ROOT / "infrastructure" / "docker" / "docker-compose.yml"


def parse_services() -> list[dict[str, str]]:
    """Extract service definitions from docker-compose.yml using regex."""
    if not COMPOSE_FILE.exists():
        return []

    text = COMPOSE_FILE.read_text()
    services = []
    current_service = None
    current_ports: list[str] = []
    in_ports = False

    for line in text.splitlines():
        # Top-level service definition (2-space indent under services:)
        match = re.match(r'^  (\w[\w-]*):$', line)
        if match and not line.strip().startswith('#'):
            # Save previous service
            if current_service:
                services.append({
                    "codename": current_service,
                    "ports": ", ".join(current_ports) if current_ports else "-",
                })
            current_service = match.group(1)
            current_ports = []
            in_ports = False
            continue

        if current_service:
            # Port definitions
            if re.match(r'^\s+ports:\s*$', line):
                in_ports = True
                continue
            if in_ports:
                port_match = re.match(r'^\s+-\s*["\']?(\d+):\d+["\']?', line)
                if port_match:
                    current_ports.append(port_match.group(1))
                elif not line.strip().startswith('-'):
                    in_ports = False

    # Save last service
    if current_service:
        services.append({
            "codename": current_service,
            "ports": ", ".join(current_ports) if current_ports else "-",
        })

    return services


def format_table(services: list[dict[str, str]]) -> str:
    """Format as a simple markdown table."""
    lines = [
        "| Codename | Port(s) |",
        "|----------|---------|",
    ]
    for svc in services:
        lines.append(f"| {svc['codename']} | {svc['ports']} |")
    return "\n".join(lines)


if __name__ == "__main__":
    mode = "--json"
    if len(sys.argv) > 1:
        mode = sys.argv[1]

    services = parse_services()

    if mode == "--table":
        print(format_table(services))
    else:
        print(json.dumps(services, indent=2))
