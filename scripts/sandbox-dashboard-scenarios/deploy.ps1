# Deploy one focused, full-stack dashboard test scenario at a time.
# Example: .\deploy.ps1 -Scenario selector-mismatch
param(
    [ValidateSet("selector-mismatch", "readiness-failing", "crashloop", "image-pull", "scaled-zero", "all")]
    [string]$Scenario = "selector-mismatch",
    [string]$Namespace = "sanicetve1-dev",
    [string]$OcPath = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "..\sandbox-test-workloads\Oc-Common.ps1")

$oc = Get-OcExecutable -OcPath $OcPath
$manifests = Join-Path $PSScriptRoot "manifests"

Invoke-Oc -OcPath $oc -OcArgs @("project", $Namespace)

if ($Scenario -eq "all") {
    Get-ChildItem -LiteralPath $manifests -Filter "sre-*.yaml" -File | ForEach-Object {
        Write-Host "==> Applying $($_.Name)"
        Invoke-Oc -OcPath $oc -OcArgs @("apply", "-f", $_.FullName, "-n", $Namespace)
    }
} else {
    $manifest = Join-Path $manifests "sre-$Scenario.yaml"
    Write-Host "==> Applying $manifest"
    Invoke-Oc -OcPath $oc -OcArgs @("apply", "-f", $manifest, "-n", $Namespace)
}

Write-Host ""
Write-Host "==> Dashboard scenario resources:"
Invoke-Oc -OcPath $oc -OcArgs @(
    "get", "deploy,svc,route,pods,endpoints", "-n", $Namespace,
    "-l", "demo.ocp-agent.io/suite=dashboard-scenarios"
)
Write-Host ""
Write-Host "Refresh the SRE dashboard and investigate the card matching the scenario name."
