[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet("healthy", "sql-timeout", "gc-thrash", "crash", "oom")]
    [string]$Scenario,
    [string]$App = "payments-api",
    [string]$OcPath = "D:\Program\OC\oc.exe",
    [string]$Context = "default/api-sno-ocpsan-com:6443/santosh-admin"
)

$ErrorActionPreference = "Stop"

$Deployments = @{
    "payments-api" = "rca-demo-app"
    "ledger-api"   = "rca-ledger-api"
    "catalog-api"  = "rca-catalog-api"
    "worker-api"   = "rca-worker-api"
}

$deployment = $Deployments[$App]
if (-not $deployment) {
    if ($Deployments.ContainsValue($App)) {
        $deployment = $App
    } else {
        throw "Unknown app '$App'. Use: $($Deployments.Keys -join ', ')"
    }
}

& $OcPath --context=$Context -n rca-demo set env "deployment/$deployment" "SCENARIO=$Scenario"
if ($LASTEXITCODE -ne 0) { throw "Failed to set scenario on $deployment" }
& $OcPath --context=$Context -n rca-demo rollout status "deployment/$deployment" --timeout=5m
if ($LASTEXITCODE -ne 0) { throw "Scenario rollout failed for $deployment" }
Write-Host "Scenario '$Scenario' is active on $App ($deployment). Logs index under app-logs-*; kube failures may take a few seconds." -ForegroundColor Green
