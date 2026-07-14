# Commit and push after a successful phase (or any milestone).
#
# Usage:
#   .\scripts\phase-git-push.ps1 -Message "Phase 7 — OCP MCP complete"
#   .\scripts\phase-git-push.ps1 -Message "Phase 8 — structured findings" -SkipTests
#   .\scripts\phase-git-push.ps1 -Message "Fix MCP session init" -DryRun
#
# First-time setup (repo not on GitHub yet):
#   1. Create empty repo: https://github.com/new  → name: SRE-Assistant
#   2. Do NOT add README/license/gitignore (this project has them)
#   3. Run this script with -Message "Initial commit: Phases 1-7"

param(
    [Parameter(Mandatory = $true)]
    [string]$Message,
    [switch]$SkipTests,
    [switch]$DryRun,
    [string]$Remote = "origin",
    [string]$Branch = "main",
    [string]$RemoteUrl = "https://github.com/sanicetve1/SRE-Assistant.git"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

function Require-Cmd($name) {
    if (-not (Get-Command $name -ErrorAction SilentlyContinue)) {
        throw "Required command not found: $name"
    }
}

Require-Cmd git

if (-not (Test-Path ".git")) {
    Write-Host "Initializing git repository..." -ForegroundColor Cyan
    git init -b $Branch
}

$remoteUrlCurrent = $null
try { $remoteUrlCurrent = git remote get-url $Remote 2>$null } catch {}
if (-not $remoteUrlCurrent) {
    git remote add $Remote $RemoteUrl
    Write-Host "Added remote $Remote -> $RemoteUrl"
}

# Block committing if .env exists and would be tracked
if (Test-Path ".env") {
    $trackedEnv = @(git ls-files .env 2>$null)
    if ($trackedEnv -contains ".env") {
        throw ".env is tracked by git. Run: git rm --cached .env"
    }
}

if (-not $SkipTests) {
    $pytest = Join-Path $root ".venv\Scripts\python.exe"
    if (Test-Path $pytest) {
        Write-Host "Running tests..." -ForegroundColor Cyan
        & $pytest -m pytest tests -q
        if ($LASTEXITCODE -ne 0) {
            throw "Tests failed - fix before pushing (or use -SkipTests)"
        }
        Write-Host "Tests passed." -ForegroundColor Green
    } else {
        Write-Host "WARNING: .venv not found - skipping tests" -ForegroundColor Yellow
    }
}

Write-Host "Running secret scan..." -ForegroundColor Cyan
& (Join-Path $root "scripts\verify-no-secrets.ps1")
if ($LASTEXITCODE -ne 0) { throw "Secret scan failed - aborting" }

git add -A
git status

# Post-add: verify .env not staged
$staged = git diff --cached --name-only
if ($staged -contains ".env") {
    git reset HEAD .env
    throw ".env was staged and has been unstaged - never commit secrets"
}

if (-not $staged) {
    Write-Host "Nothing new to commit - working tree clean." -ForegroundColor Yellow
} else {
    & (Join-Path $root "scripts\verify-no-secrets.ps1") -StagedOnly
    if ($LASTEXITCODE -ne 0) { throw "Staged secret scan failed - aborting" }

    if ($DryRun) {
        Write-Host "[DryRun] Would commit: $Message" -ForegroundColor Cyan
        git diff --cached --stat
        Write-Host "[DryRun] Skipping push." -ForegroundColor Cyan
        exit 0
    }

    git commit -m $Message
    Write-Host "Committed." -ForegroundColor Green
}

if ($DryRun) {
    Write-Host "[DryRun] Skipping push." -ForegroundColor Cyan
    exit 0
}

$remoteUrlCurrent = $null
try { $remoteUrlCurrent = git remote get-url $Remote 2>$null } catch {}
if (-not $remoteUrlCurrent) {
    git remote add $Remote $RemoteUrl
}

Write-Host "Pushing to $Remote/$Branch ..." -ForegroundColor Cyan
git push -u $Remote $Branch
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "Push failed. Common fixes:" -ForegroundColor Yellow
    Write-Host "  1. Create repo at https://github.com/new (name: SRE-Assistant, empty)"
    Write-Host "  2. Authenticate: git login via Git Credential Manager or SSH"
    Write-Host "  3. Retry: .\scripts\phase-git-push.ps1 -Message `"$Message`" -SkipTests"
    exit 1
}

Write-Host "Done. Remote: $RemoteUrl" -ForegroundColor Green
