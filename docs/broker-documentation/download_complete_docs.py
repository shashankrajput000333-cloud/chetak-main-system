#!/usr/bin/env python3
"""
Complete Broker API Documentation Downloader
Uses GitHub MCP to download complete repository documentation
and API documentation from official sources
"""
import os
import json
import requests
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
import time

# Base directory for documentation
BASE_DIR = Path(__file__).parent
TRACKING_FILE = BASE_DIR / "download_tracking.json"

# Broker configurations with GitHub info
BROKER_CONFIGS = {
    "zerodha": {
        "github_owner": "zerodha",
        "github_repo": "pykiteconnect",
        "api_docs_url": "https://kite.trade/docs/connect/v4/",
        "api_docs_dir": "api-docs",
        "sdk_version": "5.0.1",
        "api_version": "v4",
        "important_files": [
            "README.md",
            "setup.py",
            "kiteconnect/__init__.py",
            "examples"
        ]
    },
    "fyers": {
        "github_owner": "FyersDev",
        "github_repo": "fyers-api-sample-code",
        "api_docs_url": "https://myapi.fyers.in/docsv3/",
        "api_docs_dir": "api-docs",
        "sdk_version": "3.1.7",
        "api_version": "v3",
        "important_files": [
            "README.md",
            "v3/python",
            "python"
        ]
    },
    "shoonya": {
        "github_owner": "ShonnyAIO",
        "github_repo": "ShonnyAIO",
        "api_docs_url": "https://api.shoonya.com/",
        "api_docs_dir": "api-docs",
        "sdk_version": "latest",
        "api_version": "v1",
        "important_files": [
            "README.md"
        ]
    },
    "upstox": {
        "github_owner": "upstox",
        "github_repo": "upstox-python",
        "api_docs_url": "https://upstox.com/developer/api-documentation",
        "api_docs_dir": "api-docs",
        "sdk_version": "2.11.0",
        "api_version": "v2/v3",
        "important_files": [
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


def download_file_from_github(owner: str, repo: str, file_path: str, output_path: Path) -> bool:
    """Download a file from GitHub using raw content URL"""
    try:
        url = f"https://raw.githubusercontent.com/{owner}/{repo}/main/{file_path}"
        response = requests.get(url, timeout=30)
        
        if response.status_code == 200:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'wb') as f:
                f.write(response.content)
            return True
        elif response.status_code == 404:
            # Try with master branch
            url = f"https://raw.githubusercontent.com/{owner}/{repo}/master/{file_path}"
            response = requests.get(url, timeout=30)
            if response.status_code == 200:
                output_path.parent.mkdir(parents=True, exist_ok=True)
                with open(output_path, 'wb') as f:
                    f.write(response.content)
                return True
        return False
    except Exception as e:
        print(f"    [-] Error downloading {file_path}: {e}")
        return False


def download_directory_from_github(owner: str, repo: str, dir_path: str, output_dir: Path, max_depth: int = 3, current_depth: int = 0):
    """Recursively download directory contents from GitHub"""
    if current_depth >= max_depth:
        return
    
    try:
        # Use GitHub API to get directory contents
        api_url = f"https://api.github.com/repos/{owner}/{repo}/contents/{dir_path}"
        response = requests.get(api_url, timeout=30)
        
        if response.status_code == 200:
            contents = response.json()
            for item in contents:
                if item['type'] == 'file':
                    file_path = item['path']
                    download_url = item.get('download_url') or item.get('url')
                    
                    if download_url:
                        try:
                            file_response = requests.get(download_url, timeout=30)
                            if file_response.status_code == 200:
                                output_file = output_dir / item['name']
                                output_file.parent.mkdir(parents=True, exist_ok=True)
                                with open(output_file, 'wb') as f:
                                    f.write(file_response.content)
                                print(f"      [+] Downloaded: {item['name']}")
                        except Exception as e:
                            print(f"      [-] Error downloading {item['name']}: {e}")
                elif item['type'] == 'dir':
                    sub_dir = output_dir / item['name']
                    download_directory_from_github(
                        owner, repo, item['path'], sub_dir,
                        max_depth, current_depth + 1
                    )
    except Exception as e:
        print(f"    [-] Error accessing directory {dir_path}: {e}")


def download_api_documentation(url: str, output_dir: Path, broker_name: str) -> Dict:
    """Download API documentation from official sources"""
    result = {
        "status": "unknown",
        "pages_downloaded": 0,
        "error": None
    }
    
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        
        print(f"  Downloading {broker_name} API documentation...")
        
        # Download main page
        response = requests.get(url, timeout=30, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
        
        if response.status_code == 200:
            main_file = output_dir / "index.html"
            with open(main_file, 'w', encoding='utf-8') as f:
                f.write(response.text)
            result["pages_downloaded"] = 1
            result["status"] = "partial"
            print(f"    [+] Downloaded main documentation page")
            
            # Try to download additional pages (common patterns)
            additional_urls = [
                f"{url}/authentication",
                f"{url}/endpoints",
                f"{url}/websocket",
                f"{url}/examples",
            ]
            
            for add_url in additional_urls:
                try:
                    add_response = requests.get(add_url, timeout=10, headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                    })
                    if add_response.status_code == 200:
                        filename = add_url.split('/')[-1] or "index"
                        add_file = output_dir / f"{filename}.html"
                        with open(add_file, 'w', encoding='utf-8') as f:
                            f.write(add_response.text)
                        result["pages_downloaded"] += 1
                        print(f"    [+] Downloaded: {filename}.html")
                except:
                    pass
        else:
            result["status"] = "error"
            result["error"] = f"HTTP {response.status_code}"
            print(f"    [-] Could not download docs (HTTP {response.status_code})")
            
    except requests.RequestException as e:
        result["status"] = "error"
        result["error"] = str(e)
        print(f"    [-] Error downloading docs: {e}")
    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)
        print(f"    [-] Unexpected error: {e}")
    
    return result


def download_broker_docs(broker_name: str, config: Dict, tracking_data: Dict):
    """Download all documentation for a broker"""
    print(f"\n[*] Processing {broker_name.upper()}...")
    
    broker_dir = BASE_DIR / broker_name
    broker_dir.mkdir(exist_ok=True)
    
    broker_tracking = tracking_data["brokers"].get(broker_name, {})
    github_tracking = broker_tracking.get("github_files", {})
    
    # Download important files from GitHub
    print(f"  Downloading GitHub repository files...")
    owner = config["github_owner"]
    repo = config["github_repo"]
    github_dir = broker_dir / "github-repo"
    
    files_downloaded = 0
    for file_path in config.get("important_files", []):
        if '/' in file_path or file_path.endswith('/'):
            # It's a directory
            dir_name = file_path.rstrip('/')
            output_subdir = github_dir / dir_name
            print(f"    Downloading directory: {file_path}")
            download_directory_from_github(owner, repo, file_path, output_subdir)
        else:
            # It's a file
            output_file = github_dir / file_path
            if download_file_from_github(owner, repo, file_path, output_file):
                files_downloaded += 1
                print(f"    [+] Downloaded: {file_path}")
    
    # Download API documentation
    api_docs_dir = broker_dir / config["api_docs_dir"]
    docs_result = download_api_documentation(
        config["api_docs_url"],
        api_docs_dir,
        broker_name
    )
    
    # Update tracking
    broker_tracking.update({
        "github_files": {
            "owner": owner,
            "repo": repo,
            "directory": str(github_dir.relative_to(BASE_DIR)),
            "files_downloaded": files_downloaded,
            "last_check": datetime.now().isoformat(),
            "status": "completed" if files_downloaded > 0 else "partial"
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
    print("Complete Broker API Documentation Downloader")
    print("Using GitHub API and Official Documentation Sources")
    print("=" * 60)
    
    # Check if requests is available
    try:
        import requests
    except ImportError:
        print("\n[-] ERROR: 'requests' module is required!")
        print("    Install with: pip install requests")
        return
    
    tracking_data = load_tracking()
    
    # Download docs for each broker
    for broker_name, config in BROKER_CONFIGS.items():
        try:
            download_broker_docs(broker_name, config, tracking_data)
            time.sleep(1)  # Rate limiting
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
        if "github_files" in broker_data:
            github_status = broker_data["github_files"].get("status", "unknown")
            files_count = broker_data["github_files"].get("files_downloaded", 0)
            print(f"  GitHub Files: {github_status} ({files_count} files)")
        if "api_docs" in broker_data:
            docs_status = broker_data["api_docs"].get("status", "unknown")
            pages_count = broker_data["api_docs"].get("pages_downloaded", 0)
            print(f"  API Docs: {docs_status} ({pages_count} pages)")
    
    print(f"\n[+] Tracking information saved to: {TRACKING_FILE}")
    print(f"[+] Last updated: {tracking_data.get('last_updated', 'Never')}")


if __name__ == "__main__":
    main()
