#!/usr/bin/env python3
"""
Complete Broker API Documentation Downloader via GitHub MCP
Uses GitHub MCP tools to download complete repository documentation
"""
import os
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional

# Note: This script is designed to be run in an environment with GitHub MCP access
# The actual MCP calls will be made by the AI assistant

BASE_DIR = Path(__file__).parent
TRACKING_FILE = BASE_DIR / "download_tracking.json"

# Broker configurations
BROKER_CONFIGS = {
    "zerodha": {
        "github_owner": "zerodha",
        "github_repo": "pykiteconnect",
        "api_docs_url": "https://kite.trade/docs/connect/v4/",
        "sdk_version": "5.0.1",
        "api_version": "v4",
        "important_paths": [
            "README.md",
            "setup.py",
            "kiteconnect",
            "examples"
        ]
    },
    "fyers": {
        "github_owner": "FyersDev",
        "github_repo": "fyers-api-sample-code",
        "api_docs_url": "https://myapi.fyers.in/docsv3/",
        "sdk_version": "3.1.7",
        "api_version": "v3",
        "important_paths": [
            "README.md",
            "v3/python",
            "python"
        ]
    },
    "shoonya": {
        "github_owner": "ShonnyAIO",
        "github_repo": "ShonnyAIO",
        "api_docs_url": "https://api.shoonya.com/",
        "sdk_version": "latest",
        "api_version": "v1",
        "important_paths": [
            "README.md"
        ]
    },
    "upstox": {
        "github_owner": "upstox",
        "github_repo": "upstox-python",
        "api_docs_url": "https://upstox.com/developer/api-documentation",
        "sdk_version": "2.11.0",
        "api_version": "v2/v3",
        "important_paths": [
            "README.md",
            "docs",
            "examples",
            "setup.py"
        ]
    }
}


def load_tracking() -> Dict:
    """Load download tracking information"""
    if TRACKING_FILE.exists():
        with open(TRACKING_FILE, 'r') as f:
            return json.load(f)
    return {
        "last_updated": None,
        "brokers": {}
    }


def save_tracking(tracking_data: Dict):
    """Save download tracking information"""
    tracking_data["last_updated"] = datetime.now().isoformat()
    with open(TRACKING_FILE, 'w') as f:
        json.dump(tracking_data, f, indent=2)


def save_file_content(content: str, output_path: Path):
    """Save file content to disk"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(content)


def main():
    """Main function - prints instructions for MCP-based download"""
    print("=" * 60)
    print("Broker Documentation Download via GitHub MCP")
    print("=" * 60)
    print("\nThis script provides configuration for downloading via GitHub MCP.")
    print("The actual downloads will be performed using MCP tools.")
    print("\nBroker Configurations:")
    
    for broker_name, config in BROKER_CONFIGS.items():
        print(f"\n{broker_name.upper()}:")
        print(f"  GitHub: {config['github_owner']}/{config['github_repo']}")
        print(f"  API Docs: {config['api_docs_url']}")
        print(f"  Important Paths: {', '.join(config['important_paths'])}")
    
    print("\n" + "=" * 60)
    print("Run this via AI assistant with GitHub MCP access")
    print("=" * 60)


if __name__ == "__main__":
    main()
