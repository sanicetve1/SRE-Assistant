# Remove sandbox test workloads.
# Run from any directory, e.g.:
#   D:\Projects\OCP-Agent\scripts\sandbox-test-workloads\cleanup.ps1

param(
    [string]$Namespace = "sanicetve1-dev",
    [string]$OcPath = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Oc-Common.ps1")

$oc = Get-OcExecutable -OcPath $OcPath

Write-Host "==> Using oc: $oc"
Write-Host "==> Deleting test-playbook resources in $Namespace..."
Invoke-Oc -OcPath $oc -OcArgs @(
    "delete", "pod,job", "-n", $Namespace, "-l", "app=test-playbook", "--ignore-not-found"
)
Write-Host "Done."
