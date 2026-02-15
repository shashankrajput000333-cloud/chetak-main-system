#!/usr/bin/env bash
# Chetak Trading Platform -- Local Dependency Audit Script
# Usage: ./scripts/audit-deps.sh [--fix]
#
# Scans all Python and Node.js dependencies for known vulnerabilities.
# Use --fix to attempt automatic remediation where possible.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

FIX_MODE=false
if [[ "${1:-}" == "--fix" ]]; then
    FIX_MODE=true
fi

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo "========================================"
echo "Chetak Dependency Security Audit"
echo "========================================"
echo ""

# Check for required tools
check_tools() {
    local missing=()

    if ! command -v pip-audit &> /dev/null; then
        missing+=("pip-audit (pip install pip-audit)")
    fi

    if ! command -v npm &> /dev/null; then
        missing+=("npm")
    fi

    if [ ${#missing[@]} -ne 0 ]; then
        echo -e "${RED}Missing required tools:${NC}"
        for tool in "${missing[@]}"; do
            echo "  - $tool"
        done
        echo ""
        echo "Install pip-audit: pip install pip-audit"
        exit 1
    fi
}

# Audit Python dependencies
audit_python() {
    local req_file=$1
    local service_name=$2

    if [[ ! -f "$req_file" ]]; then
        echo -e "${YELLOW}Skipping $service_name: $req_file not found${NC}"
        return 0
    fi

    echo -e "\n${GREEN}[$service_name] Python Dependencies${NC}"
    echo "File: $req_file"
    echo "---"

    if $FIX_MODE; then
        pip-audit -r "$req_file" --fix 2>&1 || true
    else
        pip-audit -r "$req_file" 2>&1 || true
    fi
}

# Audit Node.js dependencies
audit_npm() {
    local pkg_dir=$1
    local service_name=$2

    if [[ ! -f "$pkg_dir/package.json" ]]; then
        echo -e "${YELLOW}Skipping $service_name: package.json not found${NC}"
        return 0
    fi

    echo -e "\n${GREEN}[$service_name] NPM Dependencies${NC}"
    echo "Directory: $pkg_dir"
    echo "---"

    (cd "$pkg_dir" && {
        if $FIX_MODE; then
            npm audit fix 2>&1 || true
        else
            npm audit 2>&1 || true
        fi
    })
}

# Main execution
check_tools

echo "Mode: $(if $FIX_MODE; then echo 'FIX'; else echo 'AUDIT'; fi)"
echo ""

# Python services
audit_python "$PROJECT_ROOT/services/backend/requirements/base.txt" "Backend"
audit_python "$PROJECT_ROOT/services/worker/requirements.txt" "Worker"
audit_python "$PROJECT_ROOT/services/simulation/requirements.txt" "Simulation"
audit_python "$PROJECT_ROOT/services/feed-processor/requirements.txt" "Feed Processor"
audit_python "$PROJECT_ROOT/services/strategy-engine/requirements.txt" "Strategy Engine"

# Node.js services
audit_npm "$PROJECT_ROOT/services/frontend" "Frontend"

echo ""
echo "========================================"
echo "Audit Complete"
echo "========================================"

if $FIX_MODE; then
    echo ""
    echo "Note: Some vulnerabilities may require manual intervention."
    echo "Review changes carefully before committing."
fi
