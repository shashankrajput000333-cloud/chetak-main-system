# sync-server-ip.ps1 — Auto-update Chetak VPS firewall with current IP
# Runs via Windows Task Scheduler every 30 minutes.
# Only triggers CSF restart if your IP actually changed.
#
# Setup (run once in admin PowerShell):
#   $action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$PWD\scripts\sync-server-ip.ps1`""
#   $trigger = New-ScheduledTaskTrigger -RepetitionInterval (New-TimeSpan -Minutes 30) -Once -At (Get-Date)
#   Register-ScheduledTask -TaskName "ChetakIPSync" -Action $action -Trigger $trigger -RunLevel Highest -Description "Sync local IP to Chetak VPS firewall"

# Resolve absolute path (works from Task Scheduler which has different CWD)
$repoRoot = (Resolve-Path "$PSScriptRoot\..").Path
$keyPath = Join-Path $repoRoot "infrastructure\vps\keys\chetak_deploy_root"
$server = "160.250.205.59"
$logFile = Join-Path $env:TEMP "chetak-ip-sync.log"

# Check if key exists
if (-not (Test-Path $keyPath)) {
    Add-Content $logFile "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ERROR: SSH key not found at $keyPath"
    exit 1
}

# Run update-chetak-ip on the server (it auto-detects IP and skips if unchanged)
$result = ssh -i $keyPath -o StrictHostKeyChecking=no -o ConnectTimeout=10 root@$server "update-chetak-ip" 2>&1

$timestamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
Add-Content $logFile "$timestamp $result"

# Keep log under 1000 lines
$lines = Get-Content $logFile -ErrorAction SilentlyContinue
if ($lines.Count -gt 1000) {
    $lines | Select-Object -Last 500 | Set-Content $logFile
}
