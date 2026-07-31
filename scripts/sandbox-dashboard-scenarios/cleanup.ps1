# Remove all resources created by the focused dashboard scenario suite.
param(
    [string]$Namespace = "sanicetve1-dev",
    [string]$OcPath = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "..\sandbox-test-workloads\Oc-Common.ps1")

$oc = Get-OcExecutable -OcPath $OcPath
Write-Host "==> Deleting dashboard scenario resources in $Namespace"
Invoke-Oc -OcPath $oc -OcArgs @(
    "delete", "all,route", "-n", $Namespace,
    "-l", "demo.ocp-agent.io/suite=dashboard-scenarios", "--ignore-not-found"
)
Write-Host "Done."
