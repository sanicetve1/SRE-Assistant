# Deploy SA0 enrichment validation workloads to the SNO.
#   & "D:\Projects\OCP-Agent\scripts\sno-enrichment-validation\deploy.ps1"
#   & "...\deploy.ps1" -Namespace sre-validate -ApplyRbac

param(
    [string]$Namespace = "sre-validate",
    [string]$OcPath = "",
    [switch]$ApplyRbac,
    [string]$AgentNamespace = "ocp-agent"
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "..\sandbox-test-workloads\Oc-Common.ps1")

$Manifests = Join-Path $PSScriptRoot "manifests"
$oc = Get-OcExecutable -OcPath $OcPath

Write-Host "==> Using oc: $oc"
Write-Host "==> Namespace: $Namespace"

# Ensure project exists
$proj = & $oc get project $Namespace -o name 2>$null
if (-not $proj) {
    Write-Host "==> Creating project $Namespace"
    Invoke-Oc -OcPath $oc -OcArgs @("new-project", $Namespace, "--display-name=SRE enrichment validation")
} else {
    Invoke-Oc -OcPath $oc -OcArgs @("project", $Namespace)
}

# Patch kustomization namespace at apply time via kustomize edit in a temp copy
$tmp = Join-Path $env:TEMP ("sno-enrich-" + [guid]::NewGuid().ToString("n"))
New-Item -ItemType Directory -Path $tmp | Out-Null
Copy-Item -Recurse -Force (Join-Path $Manifests "*") $tmp
Push-Location $tmp
try {
    # Rewrite namespace in kustomization.yaml
    $kust = Get-Content "kustomization.yaml" -Raw
    $kust = $kust -replace "namespace:\s*\S+", "namespace: $Namespace"
    Set-Content -Path "kustomization.yaml" -Value $kust -NoNewline
    Invoke-Oc -OcPath $oc -OcArgs @("apply", "-k", ".")
} finally {
    Pop-Location
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}

if ($ApplyRbac) {
    Write-Host "==> Applying agent RBAC (ocp-agent SA → $Namespace + cluster metrics/nodes)"
    $rbacPath = Join-Path $PSScriptRoot "rbac-agent.yaml"
    $rbacTmp = Join-Path $env:TEMP ("rbac-" + [guid]::NewGuid().ToString("n") + ".yaml")
    (Get-Content $rbacPath -Raw) -replace "namespace: sre-validate", "namespace: $Namespace" |
        Set-Content $rbacTmp
    # Ensure agent project exists
    $agentProj = & $oc get project $AgentNamespace -o name 2>$null
    if (-not $agentProj) {
        Write-Host "WARN: project $AgentNamespace not found — SA/bindings for agent may fail until agent is installed."
    }
    Invoke-Oc -OcPath $oc -OcArgs @("apply", "-f", $rbacTmp)
    Remove-Item $rbacTmp -ErrorAction SilentlyContinue
}

Write-Host "==> Waiting for metrics-probe rollout..."
& $oc rollout status deploy/metrics-probe -n $Namespace --timeout=180s

Write-Host ""
Write-Host "==> Workloads:"
& $oc get deploy,pods,svc,route,resourcequota,limitrange,networkpolicy,pvc -n $Namespace

Write-Host ""
Write-Host "==> Next:"
Write-Host "  1. Set agent WATCH_NAMESPACES=$Namespace and APP_CARD_ENRICHMENT=true"
Write-Host "  2. Restart agent Deployment"
Write-Host "  3. Open dashboard → select $Namespace → check CHECKLIST.md"
Write-Host "Done."
