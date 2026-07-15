param(
    [string]$Namespace = "sanicetve1-dev",
    [string]$OcPath = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "..\sandbox-test-workloads\Oc-Common.ps1")

$oc = Get-OcExecutable -OcPath $OcPath
Write-Host "==> Deleting dashboard flow demo resources in $Namespace"
Invoke-Oc -OcPath $oc -OcArgs @("delete", "-k", (Join-Path $PSScriptRoot "manifests"), "--ignore-not-found")
Write-Host "Done."
