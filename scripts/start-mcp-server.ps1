# Start openshift-mcp-server (kubernetes-mcp-server) for local OCP investigation.
#
# Prerequisites:
#   1. Cluster access — run ONE of:
#        oc login https://api.your-cluster:6443
#      or place a kubeconfig at %USERPROFILE%\.kube\config
#   2. Verify: kubectl get ns
#
# Usage:
#   .\scripts\start-mcp-server.ps1              # Docker (recommended)
#   .\scripts\start-mcp-server.ps1 -Mode npx    # Node/npx instead
#
# Then point the agent at http://localhost:8080 (host) or http://mcp:8080 (compose).

param(
    [ValidateSet("docker", "npx")]
    [string]$Mode = "docker",
    [int]$Port = 8080
)

$kubeconfig = Join-Path $env:USERPROFILE ".kube\config"

if (-not (Test-Path $kubeconfig)) {
    Write-Host "ERROR: No kubeconfig at $kubeconfig" -ForegroundColor Red
    Write-Host ""
    Write-Host "Log in to your OpenShift cluster first, for example:"
    Write-Host '  oc login https://api.YOUR_CLUSTER:6443 -u YOUR_USER'
    Write-Host ""
    Write-Host "That creates %USERPROFILE%\.kube\config automatically."
    exit 1
}

Write-Host "kubeconfig found: $kubeconfig" -ForegroundColor Green

# Quick sanity check
$kubectl = Get-Command kubectl -ErrorAction SilentlyContinue
if ($kubectl) {
    kubectl get ns --request-timeout=10s 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "WARNING: kubectl cannot reach the cluster. Token may be expired — try oc login again." -ForegroundColor Yellow
    } else {
        Write-Host "kubectl: cluster reachable" -ForegroundColor Green
    }
}

if ($Mode -eq "docker") {
    Write-Host "Starting MCP server in Docker on port $Port ..." -ForegroundColor Cyan
    docker run --rm -it --name ocp-mcp-server --user 0:0 `
        -p "${Port}:8080" `
        -v "${kubeconfig}:/root/.kube/config:ro" `
        ghcr.io/containers/kubernetes-mcp-server:latest `
        --port 8080 --disable-multi-cluster --kubeconfig /root/.kube/config
} else {
    Write-Host "Starting MCP server via npx on port $Port ..." -ForegroundColor Cyan
    $env:KUBECONFIG = $kubeconfig
    npx -y kubernetes-mcp-server@latest --port $Port --disable-multi-cluster
}
