[CmdletBinding()]
param(
    [switch]$Yes,
    [string]$OcPath = "D:\Program\OC\oc.exe",
    [string]$Context = "default/api-sno-ocpsan-com:6443/santosh-admin"
)
$ErrorActionPreference = "Stop"
if (-not $Yes) {
    $answer = Read-Host "Type REMOVE to delete observability-lab, rca-demo, their logs, and the 10 GiB PVC"
    if ($answer -cne "REMOVE") { Write-Host "Cancelled."; exit 0 }
}
& $OcPath --context=$Context delete namespace observability-lab rca-demo --wait=true
& $OcPath --context=$Context -n sre-uat delete secret sre-agent-elk --ignore-not-found
Write-Host "Elastic RCA lab removed. The GCP dynamic PVC uses reclaimPolicy Delete." -ForegroundColor Green
