param(
    [string]$Service = "backend",
    [string]$ComposeFile = "infrastructure/docker/docker-compose.yml"
)

Write-Host "Injecting failure for service: $Service"
Write-Host "Compose file: $ComposeFile"

docker compose -f $ComposeFile ps
if ($LASTEXITCODE -ne 0) {
    Write-Error "docker compose ps failed. Is Docker Desktop running?"
    exit 1
}

Write-Host "Restarting service to simulate failure/recovery..."
docker compose -f $ComposeFile restart $Service
if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to restart service: $Service"
    exit 1
}

Start-Sleep -Seconds 5

Write-Host "Current service status:"
docker compose -f $ComposeFile ps $Service

Write-Host "Failure injection complete."
