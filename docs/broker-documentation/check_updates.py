#!/usr/bin/env python3
"""
Check for updates to downloaded broker documentation
Compares current downloads with latest available versions
"""
import json
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Dict, List

BASE_DIR = Path(__file__).parent
TRACKING_FILE = BASE_DIR / "download_tracking.json"


def load_tracking() -> Dict:
    """Load download tracking information"""
    if TRACKING_FILE.exists():
        with open(TRACKING_FILE, 'r') as f:
            return json.load(f)
    return {"brokers": {}}


def check_repo_updates(broker_name: str, repo_path: Path) -> Dict:
    """Check if a repository has updates"""
    result = {
        "has_updates": False,
        "current_commit": None,
        "latest_commit": None,
        "behind_by": 0,
        "error": None
    }
    
    if not repo_path.exists() or not (repo_path / ".git").exists():
        result["error"] = "Repository not found"
        return result
    
    try:
        # Fetch latest changes
        subprocess.run(
            ["git", "fetch"],
            cwd=repo_path,
            capture_output=True,
            check=True
        )
        
        # Get current commit
        current_output = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_path,
            capture_output=True,
            text=True,
            check=True
        )
        result["current_commit"] = current_output.stdout.strip()
        
        # Get latest commit from remote
        latest_output = subprocess.run(
            ["git", "rev-parse", "origin/HEAD"],
            cwd=repo_path,
            capture_output=True,
            text=True,
            check=True
        )
        result["latest_commit"] = latest_output.stdout.strip()
        
        # Check if behind
        if result["current_commit"] != result["latest_commit"]:
            # Count commits behind
            behind_output = subprocess.run(
                ["git", "rev-list", "--count", f"{result['current_commit']}..{result['latest_commit']}"],
                cwd=repo_path,
                capture_output=True,
                text=True,
                check=True
            )
            result["behind_by"] = int(behind_output.stdout.strip())
            result["has_updates"] = result["behind_by"] > 0
        
    except subprocess.CalledProcessError as e:
        result["error"] = str(e)
    except Exception as e:
        result["error"] = str(e)
    
    return result


def main():
    """Check for updates"""
    print("=" * 60)
    print("Checking for Documentation Updates")
    print("=" * 60)
    
    tracking_data = load_tracking()
    
    updates_available = False
    
    for broker_name, broker_data in tracking_data.get("brokers", {}).items():
        print(f"\n📦 {broker_name.upper()}")
        
        if "sdk" in broker_data:
            sdk_info = broker_data["sdk"]
            sdk_dir = BASE_DIR / sdk_info.get("directory", "")
            
            if sdk_dir.exists():
                update_info = check_repo_updates(broker_name, sdk_dir)
                
                if update_info["has_updates"]:
                    updates_available = True
                    print(f"  ⚠ SDK: {update_info['behind_by']} commits behind")
                    print(f"     Current: {update_info['current_commit'][:8]}")
                    print(f"     Latest:  {update_info['latest_commit'][:8]}")
                elif update_info["error"]:
                    print(f"  ⚠ SDK: {update_info['error']}")
                else:
                    print(f"  ✓ SDK: Up to date")
            else:
                print(f"  ⚠ SDK: Directory not found")
        
        if "api_docs" in broker_data:
            docs_info = broker_data["api_docs"]
            print(f"  ℹ API Docs: {docs_info.get('status', 'unknown')}")
    
    print("\n" + "=" * 60)
    
    if updates_available:
        print("⚠ Updates available! Run download_docs.py to update.")
    else:
        print("✓ All documentation is up to date!")
    
    print(f"\nLast checked: {datetime.now().isoformat()}")


if __name__ == "__main__":
    main()
