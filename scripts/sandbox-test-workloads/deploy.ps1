# Deploy sandbox test workloads for Phase 9 playbook testing.
# Run from any directory, e.g.:
#   D:\Projects\OCP-Agent\scripts\sandbox-test-workloads\deploy.ps1
#   & "D:\Projects\OCP-Agent\scripts\sandbox-test-workloads\deploy.ps1" -OcPath "D:\Program\OC\oc.exe"

param(
    [string]$Namespace = "sanicetve1-dev",
    [string]$OcPath = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Oc-Common.ps1")

$Manifests = Join-Path (Get-SandboxScriptDir) "manifests"
$oc = Get-OcExecutable -OcPath $OcPath

Write-Host "==> Using oc: $oc"
Write-Host "==> Using namespace: $Namespace"

Invoke-Oc -OcPath $oc -OcArgs @("project", $Namespace)
Write-Host "==> Applying test workloads from: $Manifests"
Invoke-Oc -OcPath $oc -OcArgs @("apply", "-k", $Manifests)

Write-Host "==> Waiting briefly for pods to settle..."
Start-Sleep -Seconds 15

Write-Host ""
Write-Host "==> Pod status:"
Invoke-Oc -OcPath $oc -OcArgs @(
    "get", "pods", "-n", $Namespace, "-l", "app=test-playbook", "-o", "wide"
)

Write-Host ""
Write-Host "Done. Try in the agent: list pods in $Namespace"
Write-Host "If CrashLoopBackOff / ImagePullBackOff not shown yet, wait 30s and run:"
Write-Host "  & `"$oc`" get pods -n $Namespace -l app=test-playbook"
