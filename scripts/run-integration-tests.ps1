<#
.SYNOPSIS
    Run Chetak integration tests against real Docker Postgres + Redis.

.DESCRIPTION
    1. Starts the ephemeral test infrastructure (TimescaleDB + Redis).
    2. Waits for health-checks to pass.
    3. Runs pytest against tests/integration/ with the `integration` marker.
    4. Tears down containers and volumes.

.EXAMPLE
    .\scripts\run-integration-tests.ps1
    .\scripts\run-integration-tests.ps1 -KeepContainers   # skip teardown for debugging
    .\scripts\run-integration-tests.ps1 -Verbose -Filter "test_order"
#>
param(
    [switch]$KeepContainers,
    [string]$Filter = ""
)

$ErrorActionPreference = "Stop"
$ComposeFile = "infrastructure/docker/docker-compose.test.yml"

Write-Host "`n=== Chetak Integration Test Runner ===" -ForegroundColor Cyan

# ── 1. Start test infrastructure ─────────────────────────────────
Write-Host "`n[1/4] Starting test containers..." -ForegroundColor Yellow
docker compose -f $ComposeFile up -d --wait
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Failed to start test containers." -ForegroundColor Red
    exit 1
}
Write-Host "      Containers healthy." -ForegroundColor Green

# ── 2. Set environment variables ─────────────────────────────────
$env:TEST_DATABASE_URL = "postgresql://chetak_test:chetak_test_pw@localhost:15432/chetak_test"
$env:TEST_REDIS_URL    = "redis://localhost:16379/15"
$env:PYTHONPATH        = "$PWD;$PWD\services\backend"

Write-Host "`n[2/4] Environment configured:" -ForegroundColor Yellow
Write-Host "      DB:    $env:TEST_DATABASE_URL"
Write-Host "      Redis: $env:TEST_REDIS_URL"

# ── 3. Run tests ─────────────────────────────────────────────────
Write-Host "`n[3/4] Running integration tests..." -ForegroundColor Yellow

$PytestArgs = @(
    "tests/integration/"
    "-v"
    "-m", "integration"
    "--tb=short"
    "--no-header"
)
if ($Filter) {
    $PytestArgs += @("-k", $Filter)
}

python -m pytest @PytestArgs
$TestExitCode = $LASTEXITCODE

# ── 4. Teardown ──────────────────────────────────────────────────
if (-not $KeepContainers) {
    Write-Host "`n[4/4] Tearing down test containers..." -ForegroundColor Yellow
    docker compose -f $ComposeFile down -v --remove-orphans 2>$null
    Write-Host "      Containers removed." -ForegroundColor Green
} else {
    Write-Host "`n[4/4] Skipping teardown (-KeepContainers specified)." -ForegroundColor DarkYellow
    Write-Host "      To stop:  docker compose -f $ComposeFile down -v"
}

# ── Summary ──────────────────────────────────────────────────────
if ($TestExitCode -eq 0) {
    Write-Host "`nAll integration tests passed." -ForegroundColor Green
} else {
    Write-Host "`nSome tests failed (exit code: $TestExitCode)." -ForegroundColor Red
}

exit $TestExitCode
