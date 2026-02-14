#!/usr/bin/env python3
"""
Automated Broker API Documentation Downloader
Downloads SDK repositories and documentation for all brokers
"""
import os
import json
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
import shutil

# Try to import requests, make it optional
try:
    import requests
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False
    print("Warning: 'requests' module not found. HTML documentation downloads will be skipped.")
    print("Install with: pip install requests")

# Base directory for documentation
BASE_DIR = Path(__file__).parent
TRACKING_FILE = BASE_DIR / "download_tracking.json"

# Broker configurations
BROKER_CONFIGS = {
    "zerodha": {
        "sdk_repo": "https://github.com/zerodha/pykiteconnect.git",
        "sdk_dir": "kiteconnect-sdk",
        "api_docs_url": "https://kite.trade/docs/connect/v4/",
        "api_docs_dir": "api-docs",
        "sdk_version": "5.0.1",
        "api_version": "v4"
    },
    "fyers": {
        "sdk_repo": "https://github.com/FyersDev/fyers-api-sample-code.git",
        "sdk_dir": "fyers-api-py",
        "api_docs_url": "https://myapi.fyers.in/docsv3/",
        "api_docs_dir": "api-docs",
        "sdk_version": "3.1.7",
        "api_version": "v3"
    },
    "shoonya": {
        "sdk_repo": "https://github.com/ShonnyAIO/ShonnyAIO.git",
        "sdk_dir": "ShonnyAIO",
        "api_docs_url": "https://api.shoonya.com/",
        "api_docs_dir": "api-docs",
        "sdk_version": "latest",
        "api_version": "v1"
    },
    "upstox": {
        "sdk_repo": "https://github.com/upstox/upstox-python.git",
        "sdk_dir": "upstox-python-sdk",
        "api_docs_url": "https://upstox.com/developer/api-documentation",
        "api_docs_dir": "api-docs",
        "sdk_version": "2.11.0",
        "api_version": "v2/v3"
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


def clone_or_update_repo(repo_url: str, target_dir: Path, broker_name: str) -> Dict:
    """Clone or update a git repository"""
    result = {
        "status": "unknown",
        "commit": None,
        "last_updated": None,
        "error": None
    }
    
    try:
        if target_dir.exists() and (target_dir / ".git").exists():
            # Update existing repo
            print(f"  Updating {broker_name} SDK repository...")
            subprocess.run(
                ["git", "pull"],
                cwd=target_dir,
                check=True,
                capture_output=True,
                text=True
            )
            # Get latest commit
            commit_output = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=target_dir,
                capture_output=True,
                text=True,
                check=True
            )
            result["status"] = "updated"
            result["commit"] = commit_output.stdout.strip()
        else:
            # Clone new repo
            print(f"  Cloning {broker_name} SDK repository...")
            if target_dir.exists():
                shutil.rmtree(target_dir)
            subprocess.run(
                ["git", "clone", repo_url, str(target_dir)],
                check=True,
                capture_output=True,
                text=True
            )
            # Get commit
            commit_output = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=target_dir,
                capture_output=True,
                text=True,
                check=True
            )
            result["status"] = "cloned"
            result["commit"] = commit_output.stdout.strip()
        
        result["last_updated"] = datetime.now().isoformat()
        print(f"  [+] {broker_name} SDK: {result['status']} (commit: {result['commit'][:8]})")
        
    except subprocess.CalledProcessError as e:
        result["status"] = "error"
        result["error"] = str(e)
        print(f"  [-] Error updating {broker_name} SDK: {e}")
    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)
        print(f"  ✗ Unexpected error for {broker_name}: {e}")
    
    return result


def download_html_docs(url: str, output_dir: Path, broker_name: str) -> Dict:
    """Download HTML documentation (basic implementation)"""
    result = {
        "status": "unknown",
        "pages_downloaded": 0,
        "error": None
    }
    
    if not HAS_REQUESTS:
        result["status"] = "skipped"
        result["error"] = "requests module not available"
        return result
    
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Try to download main page
        print(f"  Downloading {broker_name} API documentation...")
        response = requests.get(url, timeout=30, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
        
        if response.status_code == 200:
            # Save main page
            main_file = output_dir / "index.html"
            with open(main_file, 'w', encoding='utf-8') as f:
                f.write(response.text)
            result["pages_downloaded"] = 1
            result["status"] = "partial"
            print(f"  [+] Downloaded main page for {broker_name}")
        else:
            result["status"] = "error"
            result["error"] = f"HTTP {response.status_code}"
            print(f"  [!] Could not download {broker_name} docs (HTTP {response.status_code})")
            
    except requests.RequestException as e:
        result["status"] = "error"
        result["error"] = str(e)
        print(f"  [!] Could not download {broker_name} docs: {e}")
    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)
        print(f"  [-] Unexpected error downloading {broker_name} docs: {e}")
    
    return result


def download_broker_docs(broker_name: str, config: Dict, tracking_data: Dict):
    """Download all documentation for a broker"""
    print(f"\n[*] Processing {broker_name.upper()}...")
    
    broker_dir = BASE_DIR / broker_name
    broker_dir.mkdir(exist_ok=True)
    
    broker_tracking = tracking_data["brokers"].get(broker_name, {})
    
    # Download SDK repository
    sdk_dir = broker_dir / config["sdk_dir"]
    sdk_result = clone_or_update_repo(
        config["sdk_repo"],
        sdk_dir,
        broker_name
    )
    
    # Download API documentation
    api_docs_dir = broker_dir / config["api_docs_dir"]
    docs_result = download_html_docs(
        config["api_docs_url"],
        api_docs_dir,
        broker_name
    )
    
    # Update tracking
    broker_tracking.update({
        "sdk": {
            "repo_url": config["sdk_repo"],
            "directory": str(sdk_dir.relative_to(BASE_DIR)),
            "version": config["sdk_version"],
            "last_check": datetime.now().isoformat(),
            **sdk_result
        },
        "api_docs": {
            "url": config["api_docs_url"],
            "directory": str(api_docs_dir.relative_to(BASE_DIR)),
            "api_version": config["api_version"],
            "last_check": datetime.now().isoformat(),
            **docs_result
        }
    })
    
    tracking_data["brokers"][broker_name] = broker_tracking


def main():
    """Main download function"""
    print("=" * 60)
    print("Broker API Documentation Downloader")
    print("=" * 60)
    
    tracking_data = load_tracking()
    
    # Download docs for each broker
    for broker_name, config in BROKER_CONFIGS.items():
        try:
            download_broker_docs(broker_name, config, tracking_data)
        except Exception as e:
            print(f"\n[-] Failed to process {broker_name}: {e}")
            continue
    
    # Save tracking information
    save_tracking(tracking_data)
    
    print("\n" + "=" * 60)
    print("Download Summary")
    print("=" * 60)
    
    for broker_name, broker_data in tracking_data["brokers"].items():
        print(f"\n{broker_name.upper()}:")
        if "sdk" in broker_data:
            sdk_status = broker_data["sdk"].get("status", "unknown")
            print(f"  SDK: {sdk_status}")
        if "api_docs" in broker_data:
            docs_status = broker_data["api_docs"].get("status", "unknown")
            print(f"  API Docs: {docs_status}")
    
    print(f"\n[+] Tracking information saved to: {TRACKING_FILE}")
    print(f"[+] Last updated: {tracking_data.get('last_updated', 'Never')}")


if __name__ == "__main__":
    main()
