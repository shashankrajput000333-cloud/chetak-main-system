#!/bin/bash
# Automated Broker API Documentation Downloader (Bash version)
# Downloads SDK repositories for all brokers

set -e

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$BASE_DIR"

echo "============================================================"
echo "Broker API Documentation Downloader"
echo "============================================================"

# Function to clone or update a repository
clone_or_update_repo() {
    local broker_name=$1
    local repo_url=$2
    local target_dir=$3
    
    echo ""
    echo "📦 Processing $broker_name..."
    
    if [ -d "$target_dir" ] && [ -d "$target_dir/.git" ]; then
        echo "  Updating $broker_name SDK repository..."
        cd "$target_dir"
        git pull || echo "  ⚠ Warning: Could not update $broker_name"
        cd "$BASE_DIR/$broker_name"
    else
        echo "  Cloning $broker_name SDK repository..."
        if [ -d "$target_dir" ]; then
            rm -rf "$target_dir"
        fi
        git clone "$repo_url" "$target_dir" || echo "  ✗ Error: Could not clone $broker_name"
    fi
    
    if [ -d "$target_dir" ]; then
        local commit=$(cd "$target_dir" && git rev-parse HEAD 2>/dev/null || echo "unknown")
        echo "  ✓ $broker_name SDK: $(cd "$target_dir" && git rev-parse --short HEAD 2>/dev/null || echo 'unknown')"
    fi
}

# Create broker directories
mkdir -p zerodha fyers shoonya upstox

# Zerodha
clone_or_update_repo "Zerodha" \
    "https://github.com/zerodha/kiteconnect.git" \
    "zerodha/kiteconnect-sdk"

# Fyers
clone_or_update_repo "Fyers" \
    "https://github.com/FyersDev/fyers-api-py.git" \
    "fyers/fyers-api-py"

# Shoonya
clone_or_update_repo "Shoonya" \
    "https://github.com/ShonnyAIO/ShonnyAIO.git" \
    "shoonya/ShonnyAIO"

# Upstox
clone_or_update_repo "Upstox" \
    "https://github.com/upstox/upstox-python-sdk.git" \
    "upstox/upstox-python-sdk"

echo ""
echo "============================================================"
echo "Download Complete!"
echo "============================================================"
echo ""
echo "Note: For HTML documentation, use the Python script:"
echo "  python download_docs.py"
echo ""
