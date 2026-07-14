# Scan tracked/staged files for common secret patterns before git commit.
# Exit 0 = clean, 1 = potential secret found.

param(
    [switch]$StagedOnly
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

$patterns = @(
    'sk-proj-[A-Za-z0-9_-]{20,}',
    'sk-[A-Za-z0-9]{32,}',
    'ghp_[A-Za-z0-9]{20,}',
    'gho_[A-Za-z0-9]{20,}',
    'xox[baprs]-[A-Za-z0-9-]{10,}',
    '-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----'
)

$blockedPaths = @(
    '\.env$',
    '\\\.env\.',
    'kubeconfig$',
    '\.pem$',
    '\.key$'
)

function Get-ScanFiles {
    if ($StagedOnly) {
        $names = git diff --cached --name-only --diff-filter=ACM 2>$null
        if (-not $names) { return @() }
        return $names | ForEach-Object { Join-Path $root $_ } | Where-Object { Test-Path $_ -PathType Leaf }
    }
    return git ls-files | ForEach-Object { Join-Path $root $_ } | Where-Object { Test-Path $_ -PathType Leaf }
}

$files = Get-ScanFiles
$issues = @()

foreach ($file in $files) {
    $rel = $file.Substring($root.Length + 1)
    foreach ($bp in $blockedPaths) {
        if ($rel -match $bp) {
            $issues += "Blocked path should not be tracked: $rel"
        }
    }
    if ($rel -eq '.env') { continue }
    $content = Get-Content -Path $file -Raw -ErrorAction SilentlyContinue
    if (-not $content) { continue }
    foreach ($pat in $patterns) {
        if ($content -match $pat) {
            $issues += "Pattern match in $rel ($pat)"
        }
    }
}

# Ensure .env is not staged
$staged = git diff --cached --name-only 2>$null
if ($staged -contains '.env') {
    $issues += ".env is staged - unstage it before committing"
}

if ($issues.Count -gt 0) {
    Write-Host "SECRET SCAN FAILED" -ForegroundColor Red
    $issues | ForEach-Object { Write-Host "  - $_" -ForegroundColor Red }
    exit 1
}

Write-Host "Secret scan passed ($($files.Count) file(s) checked)." -ForegroundColor Green
exit 0
