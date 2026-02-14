#!/usr/bin/env python3
"""
Automated Documentation Updater
Keeps all broker API documentation up to date using:
1. Git pull for SDK repositories
2. GitHub MCP for file downloads
3. API documentation scraping
"""
import json
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Dict

BASE_DIR = Path(__file__).parent
TRACKING_FILE = BASE_DIR / "download_tracking.json"


def load_tracking() -> Dict:
    """Load download tracking information"""
    if TRACKING_FILE.exists():
        with open(TRACKING_FILE, 'r') as f:
            return json.load(f)
    return {"brokers": {}}


def save_tracking(tracking_data: Dict):
    """Save download tracking information"""
    tracking_data["last_updated"] = datetime.now().isoformat()
    with open(TRACKING_FILE, 'w') as f:
        json.dump(tracking_data, f, indent=2)


def update_git_repos():
    """Update all git repositories"""
    print("=" * 60)
    print("Updating Git Repositories")
    print("=" * 60)
    
    repos = {
        "zerodha": BASE_DIR / "zerodha" / "kiteconnect-sdk",
        "fyers": BASE_DIR / "fyers" / "fyers-api-py",
        "shoonya": BASE_DIR / "shoonya" / "ShonnyAIO",
        "upstox": BASE_DIR / "upstox" / "upstox-python-sdk"
    }
    
    tracking_data = load_tracking()
    
    for broker_name, repo_path in repos.items():
        if repo_path.exists() and (repo_path / ".git").exists():
            print(f"\n[*] Updating {broker_name}...")
            try:
                subprocess.run(
                    ["git", "pull"],
                    cwd=repo_path,
                    check=True,
                    capture_output=True,
                    text=True
                )
                commit_output = subprocess.run(
                    ["git", "rev-parse", "HEAD"],
                    cwd=repo_path,
                    capture_output=True,
                    text=True,
                    check=True
                )
                commit = commit_output.stdout.strip()
                print(f"    [+] Updated to commit: {commit[:8]}")
                
                # Update tracking
                if broker_name not in tracking_data["brokers"]:
                    tracking_data["brokers"][broker_name] = {}
                if "sdk" not in tracking_data["brokers"][broker_name]:
                    tracking_data["brokers"][broker_name]["sdk"] = {}
                tracking_data["brokers"][broker_name]["sdk"].update({
                    "last_updated": datetime.now().isoformat(),
                    "commit": commit,
                    "status": "updated"
                })
            except subprocess.CalledProcessError as e:
                print(f"    [-] Error updating {broker_name}: {e}")
        else:
            print(f"    [!] Repository not found: {repo_path}")
    
    save_tracking(tracking_data)
    print("\n[+] Git repositories updated!")


def check_for_updates():
    """Check if repositories have updates"""
    print("\n" + "=" * 60)
    print("Checking for Updates")
    print("=" * 60)
    
    repos = {
        "zerodha": BASE_DIR / "zerodha" / "kiteconnect-sdk",
        "fyers": BASE_DIR / "fyers" / "fyers-api-py",
        "shoonya": BASE_DIR / "shoonya" / "ShonnyAIO",
        "upstox": BASE_DIR / "upstox" / "upstox-python-sdk"
    }
    
    updates_available = False
    
    for broker_name, repo_path in repos.items():
        if repo_path.exists() and (repo_path / ".git").exists():
            try:
                # Fetch latest
                subprocess.run(
                    ["git", "fetch"],
                    cwd=repo_path,
                    check=True,
                    capture_output=True
                )
                
                # Check if behind
                current = subprocess.run(
                    ["git", "rev-parse", "HEAD"],
                    cwd=repo_path,
                    capture_output=True,
                    text=True,
                    check=True
                ).stdout.strip()
                
                latest = subprocess.run(
                    ["git", "rev-parse", "origin/HEAD"],
                    cwd=repo_path,
                    capture_output=True,
                    text=True,
                    check=True
                ).stdout.strip()
                
                if current != latest:
                    updates_available = True
                    behind = subprocess.run(
                        ["git", "rev-list", "--count", f"{current}..{latest}"],
                        cwd=repo_path,
                        capture_output=True,
                        text=True,
                        check=True
                    ).stdout.strip()
                    print(f"\n[*] {broker_name}: {behind} commits behind")
                    print(f"    Current: {current[:8]}")
                    print(f"    Latest:  {latest[:8]}")
                else:
                    print(f"\n[+] {broker_name}: Up to date")
            except Exception as e:
                print(f"\n[!] {broker_name}: Error checking updates - {e}")
    
    if updates_available:
        print("\n[!] Updates available! Run update_git_repos() to update.")
    else:
        print("\n[+] All repositories are up to date!")
    
    return updates_available


def main():
    """Main update function"""
    print("=" * 60)
    print("Broker API Documentation Updater")
    print("=" * 60)
    
    # Check for updates
    updates = check_for_updates()
    
    if updates:
        response = input("\nUpdate repositories now? (y/n): ")
        if response.lower() == 'y':
            update_git_repos()
        else:
            print("Skipping update.")
    else:
        print("\nAll documentation is up to date!")
    
    print(f"\n[+] Last checked: {datetime.now().isoformat()}")


if __name__ == "__main__":
    main()
