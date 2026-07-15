# Deploy three full-stack demo apps for dashboard flow testing.

# Run from anywhere:

#   & "D:\Projects\OCP-Agent\scripts\sandbox-app-flows\deploy.ps1"



param(

    [string]$Namespace = "sanicetve1-dev",

    [string]$OcPath = ""

)



$ErrorActionPreference = "Stop"

. (Join-Path $PSScriptRoot "..\sandbox-test-workloads\Oc-Common.ps1")



$Manifests = Join-Path $PSScriptRoot "manifests"

$oc = Get-OcExecutable -OcPath $OcPath



Write-Host "==> Using oc: $oc"

Write-Host "==> Namespace: $Namespace"

Invoke-Oc -OcPath $oc -OcArgs @("project", $Namespace)

Invoke-Oc -OcPath $oc -OcArgs @("apply", "-k", $Manifests)



Write-Host "==> Waiting for workloads to settle (45s)..."

Start-Sleep -Seconds 45



Write-Host ""

Write-Host "==> Deployments / StatefulSets:"

Invoke-Oc -OcPath $oc -OcArgs @(

    "get", "deploy,statefulset", "-n", $Namespace,

    "-l", "demo.ocp-agent.io/suite=app-flows"

)



Write-Host ""

Write-Host "==> Pods:"

Invoke-Oc -OcPath $oc -OcArgs @(

    "get", "pods", "-n", $Namespace,

    "-l", "demo.ocp-agent.io/suite=app-flows", "-o", "wide"

)



Write-Host ""

Write-Host "==> Services:"

Invoke-Oc -OcPath $oc -OcArgs @(

    "get", "svc", "-n", $Namespace,

    "-l", "demo.ocp-agent.io/suite=app-flows"

)



Write-Host ""

Write-Host "==> Routes:"

Invoke-Oc -OcPath $oc -OcArgs @(

    "get", "routes", "-n", $Namespace,

    "-l", "demo.ocp-agent.io/suite=app-flows"

)



Write-Host ""

Write-Host "==> Endpoints (ready backends):"

Invoke-Oc -OcPath $oc -OcArgs @(

    "get", "endpoints", "-n", $Namespace,

    "flow-healthy", "flow-degraded", "flow-broken"

)



Write-Host ""
Write-Host "Done. Test URLs with:"
$healthyHost = (& $oc get route flow-healthy -n $Namespace -o jsonpath='{.spec.host}')
$degradedHost = (& $oc get route flow-degraded -n $Namespace -o jsonpath='{.spec.host}')
$brokenHost = (& $oc get route flow-broken -n $Namespace -o jsonpath='{.spec.host}')
Write-Host "  curl.exe -k https://$healthyHost"
Write-Host "  curl.exe -k https://$degradedHost   # run several times (~50% HTTP 500)"
Write-Host "  curl.exe -k https://$brokenHost     # expect backend failure (no endpoints)"
