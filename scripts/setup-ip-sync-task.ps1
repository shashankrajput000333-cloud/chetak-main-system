# Run this ONCE in admin PowerShell to create the scheduled task:
#   powershell -ExecutionPolicy Bypass -File scripts\setup-ip-sync-task.ps1

$scriptPath = Join-Path $PSScriptRoot "sync-server-ip.ps1"

if (-not (Test-Path $scriptPath)) {
    Write-Host "ERROR: $scriptPath not found" -ForegroundColor Red
    exit 1
}

# Remove existing task if any
$existing = Get-ScheduledTask -TaskName "ChetakIPSync" -ErrorAction SilentlyContinue
if ($existing) {
    Write-Host "Removing existing ChetakIPSync task..."
    Unregister-ScheduledTask -TaskName "ChetakIPSync" -Confirm:$false
}

# Create new task — runs every 30 minutes
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$scriptPath`""

$trigger = New-ScheduledTaskTrigger -RepetitionInterval (New-TimeSpan -Minutes 30) -Once -At (Get-Date)

$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable

Register-ScheduledTask `
    -TaskName "ChetakIPSync" `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Description "Sync local IP to Chetak VPS firewall every 30 min" `
    -Force

Write-Host ""
Write-Host "ChetakIPSync task created!" -ForegroundColor Green
Write-Host "  Runs every 30 minutes"
Write-Host "  Script: $scriptPath"
Write-Host "  Log: $env:TEMP\chetak-ip-sync.log"
Write-Host ""
Write-Host "To test now: Start-ScheduledTask -TaskName ChetakIPSync"
Write-Host "To check log: Get-Content $env:TEMP\chetak-ip-sync.log -Tail 5"
Write-Host "To remove: Unregister-ScheduledTask -TaskName ChetakIPSync"
