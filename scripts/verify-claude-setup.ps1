#!/usr/bin/env pwsh
# Chetak Trading Platform - Claude Code Setup Verification
# Verifies that all required tools and configurations are in place

Write-Host "🔍 Verifying Claude Code Setup..." -ForegroundColor Cyan
Write-Host ""

$errors = 0
$warnings = 0

# Function to check command
function Test-Command {
    param(
        [string]$Command,
        [string]$Name,
        [string]$InstallHint = ""
    )
    
    try {
        $null = Get-Command $Command -ErrorAction Stop
        Write-Host "✅ $Name installed" -ForegroundColor Green
        
        # Show version if available
        $version = & $Command --version 2>&1 | Select-Object -First 1
        Write-Host "   Version: $version" -ForegroundColor Gray
        return $true
    }
    catch {
        Write-Host "❌ $Name NOT found" -ForegroundColor Red
        if ($InstallHint) {
            Write-Host "   Install: $InstallHint" -ForegroundColor Yellow
        }
        $script:errors++
        return $false
    }
}

# Check Claude CLI
Write-Host "📦 Claude CLI" -ForegroundColor Yellow
Test-Command -Command "claude" -Name "Claude Code CLI" -InstallHint "Visit https://claude.ai/download"
Write-Host ""

# Check Python tools
Write-Host "🐍 Python Tools" -ForegroundColor Yellow
Test-Command -Command "python" -Name "Python" -InstallHint "Install Python 3.12+"
Test-Command -Command "ruff" -Name "Ruff" -InstallHint "pip install ruff"
Test-Command -Command "mypy" -Name "Mypy" -InstallHint "pip install mypy"
Test-Command -Command "pytest" -Name "Pytest" -InstallHint "pip install pytest"
Write-Host ""

# Check Node tools
Write-Host "📦 Node Tools" -ForegroundColor Yellow
Test-Command -Command "node" -Name "Node.js" -InstallHint "Install Node.js 18+"
Test-Command -Command "npm" -Name "npm" -InstallHint "Comes with Node.js"
Write-Host ""

# Check Git
Write-Host "📝 Version Control" -ForegroundColor Yellow
Test-Command -Command "git" -Name "Git" -InstallHint "Install Git"
if (Test-Command -Command "gh" -Name "GitHub CLI (optional)" -InstallHint "Install gh CLI") {
    # Check gh auth status
    try {
        $authStatus = gh auth status 2>&1
        if ($authStatus -match "Logged in") {
            Write-Host "   ✅ GitHub CLI authenticated" -ForegroundColor Green
        }
        else {
            Write-Host "   ⚠️  GitHub CLI not authenticated" -ForegroundColor Yellow
            Write-Host "   Run: gh auth login" -ForegroundColor Yellow
            $script:warnings++
        }
    }
    catch {
        Write-Host "   ⚠️  GitHub CLI not authenticated" -ForegroundColor Yellow
        $script:warnings++
    }
}
Write-Host ""

# Check Docker (optional)
Write-Host "🐳 Containerization (optional)" -ForegroundColor Yellow
Test-Command -Command "docker" -Name "Docker" -InstallHint "Install Docker Desktop"
Write-Host ""

# Check configuration files
Write-Host "⚙️  Configuration Files" -ForegroundColor Yellow

$configFiles = @(
    @{Path = ".claude\settings.json"; Required = $true},
    @{Path = ".claude\settings.local.json"; Required = $true},
    @{Path = ".cursor\agent-config.json"; Required = $true},
    @{Path = "CLAUDE.md"; Required = $true},
    @{Path = ".env"; Required = $false; Hint = "Copy from .env.example"}
)

foreach ($file in $configFiles) {
    if (Test-Path $file.Path) {
        Write-Host "✅ $($file.Path) exists" -ForegroundColor Green
    }
    else {
        if ($file.Required) {
            Write-Host "❌ $($file.Path) NOT found" -ForegroundColor Red
            if ($file.Hint) {
                Write-Host "   $($file.Hint)" -ForegroundColor Yellow
            }
            $script:errors++
        }
        else {
            Write-Host "⚠️  $($file.Path) NOT found (optional)" -ForegroundColor Yellow
            if ($file.Hint) {
                Write-Host "   $($file.Hint)" -ForegroundColor Yellow
            }
            $script:warnings++
        }
    }
}
Write-Host ""

# Check environment variables (if .env exists)
if (Test-Path ".env") {
    Write-Host "🔐 Environment Variables" -ForegroundColor Yellow
    
    $envContent = Get-Content ".env" -Raw
    
    $requiredVars = @(
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_ALLOWED_CHAT_IDS"
    )
    
    foreach ($var in $requiredVars) {
        if ($envContent -match "$var=\s*$") {
            Write-Host "⚠️  $var is empty" -ForegroundColor Yellow
            Write-Host "   Set this in .env for Telegram bot" -ForegroundColor Yellow
            $script:warnings++
        }
        elseif ($envContent -match "$var=") {
            Write-Host "✅ $var is set" -ForegroundColor Green
        }
        else {
            Write-Host "❌ $var is missing" -ForegroundColor Red
            $script:errors++
        }
    }
    Write-Host ""
}

# Check skills directory
Write-Host "🎯 Claude Skills" -ForegroundColor Yellow
if (Test-Path ".cursor\skills") {
    $skills = Get-ChildItem ".cursor\skills" -Directory
    Write-Host "✅ Found $($skills.Count) skills:" -ForegroundColor Green
    foreach ($skill in $skills) {
        if (Test-Path "$($skill.FullName)\SKILL.md") {
            Write-Host "   • $($skill.Name)" -ForegroundColor Gray
        }
        else {
            Write-Host "   ⚠️  $($skill.Name) (missing SKILL.md)" -ForegroundColor Yellow
            $script:warnings++
        }
    }
}
else {
    Write-Host "❌ .cursor\skills directory NOT found" -ForegroundColor Red
    $script:errors++
}
Write-Host ""

# Summary
Write-Host "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor Cyan
Write-Host "📊 Summary" -ForegroundColor Cyan
Write-Host "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor Cyan

if ($errors -eq 0 -and $warnings -eq 0) {
    Write-Host "✅ All checks passed! Claude Code setup is complete." -ForegroundColor Green
    exit 0
}
elseif ($errors -eq 0) {
    Write-Host "⚠️  Setup complete with $warnings warning(s)" -ForegroundColor Yellow
    Write-Host "   Review warnings above and fix if needed" -ForegroundColor Yellow
    exit 0
}
else {
    Write-Host "❌ Setup incomplete: $errors error(s), $warnings warning(s)" -ForegroundColor Red
    Write-Host "   Fix errors above before using Claude Code" -ForegroundColor Red
    exit 1
}
