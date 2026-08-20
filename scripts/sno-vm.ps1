<#
.SYNOPSIS
Safely starts, stops, or checks the GCP-hosted Single Node OpenShift lab.

.DESCRIPTION
The stop workflow drains and cordons the SNO node before stopping the GCE VM.
The start workflow starts the VM, waits for the OpenShift API, uncordons the
node, and verifies ingress and the SRE Agent.

No tokens, kubeconfig contents, or private keys are copied into this script.

.EXAMPLE
.\scripts\sno-vm.ps1 status
.\scripts\sno-vm.ps1 stop
.\scripts\sno-vm.ps1 start
.\scripts\sno-vm.ps1 stop -Yes
#>

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet("start", "stop", "status")]
    [string]$Action,

    [switch]$Yes,

    [string]$ProjectId = "project-8df98732-eb2b-4bba-95c",
    [string]$Zone = "us-east1-b",
    [string]$InstanceName = "sno-2vxmj-master-0",
    [string]$NodeName = "sno-2vxmj-master-0",
    [string]$GcloudPath = "D:\GCLI\google-cloud-sdk\bin\gcloud.cmd",
    [string]$WslOcPath = "/home/santosh/ocp-sno/bin/oc",
    [string]$WslKubeconfig = "/home/santosh/ocp-sno/sno-install-us-east1-b/auth/kubeconfig",
    [string]$WslSshKey = "/home/santosh/.ssh/id_ed25519",
    [string]$ConsoleUrl = "https://console-openshift-console.apps.sno.ocpsan.com",
    [string]$AgentUrl = "http://sre.ocpsan.com"
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

function Write-Step([string]$Message) {
    Write-Host "`n==> $Message" -ForegroundColor Cyan
}

function Require-File([string]$Path, [string]$Description) {
    if (-not (Test-Path -LiteralPath $Path)) {
        throw "$Description not found: $Path"
    }
}

function Expand-CommandArguments {
    param([object[]]$Items)

    $expanded = @()
    foreach ($item in $Items) {
        if ($item -is [System.Array]) {
            $expanded += @(Expand-CommandArguments -Items $item)
        }
        else {
            $expanded += [string]$item
        }
    }
    return $expanded
}

function Invoke-Gcloud {
    param(
        [Parameter(ValueFromRemainingArguments = $true)]
        [object[]]$GcloudArgs
    )

    $flatArgs = @(Expand-CommandArguments -Items $GcloudArgs)
    & $GcloudPath @flatArgs
    if ($LASTEXITCODE -ne 0) {
        throw "gcloud command failed (exit $LASTEXITCODE): $($flatArgs -join ' ')"
    }
}

function Get-GcloudValue {
    param([string[]]$GcloudArgs)

    $value = (& $GcloudPath @GcloudArgs)
    if ($LASTEXITCODE -ne 0) {
        throw "gcloud query failed (exit $LASTEXITCODE): $($GcloudArgs -join ' ')"
    }
    return (($value -join "`n").Trim())
}

function Invoke-Oc {
    param(
        [Parameter(ValueFromRemainingArguments = $true)]
        [object[]]$OcArgs
    )

    $flatArgs = @(Expand-CommandArguments -Items $OcArgs)
    & wsl.exe $WslOcPath --kubeconfig $WslKubeconfig @flatArgs
    if ($LASTEXITCODE -ne 0) {
        throw "oc command failed (exit $LASTEXITCODE): $($flatArgs -join ' ')"
    }
}

function Test-Oc {
    param([object[]]$OcArgs)

    $flatArgs = @(Expand-CommandArguments -Items $OcArgs)
    # Readiness probes are expected to fail while the API is booting. Prevent
    # native stderr from becoming a terminating PowerShell error so Wait-Until
    # can retry until the command succeeds or its timeout is reached.
    $previousErrorActionPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        & wsl.exe $WslOcPath --kubeconfig $WslKubeconfig @flatArgs *> $null
        return ($LASTEXITCODE -eq 0)
    }
    finally {
        $ErrorActionPreference = $previousErrorActionPreference
    }
}

function Get-VmStatus {
    return Get-GcloudValue @(
        "compute", "instances", "describe", $InstanceName,
        "--project=$ProjectId", "--zone=$Zone", "--format=get(status)"
    )
}

function Get-VmExternalIp {
    return Get-GcloudValue @(
        "compute", "instances", "describe", $InstanceName,
        "--project=$ProjectId", "--zone=$Zone",
        "--format=get(networkInterfaces[0].accessConfigs[0].natIP)"
    )
}

function Wait-Until {
    param(
        [Parameter(Mandatory = $true)]
        [scriptblock]$Condition,
        [Parameter(Mandatory = $true)]
        [string]$Description,
        [int]$TimeoutSeconds = 900,
        [int]$IntervalSeconds = 10
    )

    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        if (& $Condition) {
            Write-Host "${Description}: ready" -ForegroundColor Green
            return
        }
        Write-Host "${Description}: waiting..." -ForegroundColor DarkGray
        Start-Sleep -Seconds $IntervalSeconds
    } while ((Get-Date) -lt $deadline)

    throw "Timed out after $TimeoutSeconds seconds waiting for: $Description"
}

function Show-Status {
    Write-Step "GCP VM"
    $status = Get-VmStatus
    Write-Host "Status: $status"

    if ($status -ne "RUNNING") {
        Write-Host "The OpenShift API and workloads are unavailable while the VM is stopped." -ForegroundColor Yellow
        return
    }

    $externalIp = Get-VmExternalIp
    Write-Host "External IP: $externalIp"
    Write-Host "SSH: ssh -o IdentitiesOnly=yes -i $WslSshKey core@$externalIp"

    Write-Step "OpenShift"
    if (-not (Test-Oc @("whoami", "--request-timeout=10s"))) {
        Write-Host "OpenShift API is not ready or the kubeconfig is unavailable." -ForegroundColor Yellow
        return
    }

    Invoke-Oc "whoami"
    Invoke-Oc "get", "node", $NodeName, "-o", "wide"
    Invoke-Oc "get", "mcp", "master", "-o", "wide"

    Write-Step "Ingress and SRE Agent"
    Invoke-Oc "get", "pod", "-n", "openshift-ingress", "-o", "wide"
    if (Test-Oc @("get", "namespace", "sre-uat")) {
        Invoke-Oc "get", "deployment,pod,service,route", "-n", "sre-uat", "-o", "wide"
    }

    Write-Host "`nConsole: $ConsoleUrl"
    Write-Host "Agent route: $AgentUrl"
}

function Stop-Sno {
    $status = Get-VmStatus
    if ($status -eq "TERMINATED") {
        Write-Host "VM is already stopped." -ForegroundColor Yellow
        return
    }
    if ($status -ne "RUNNING") {
        throw "VM is in unexpected state '$status'. Wait for RUNNING or TERMINATED before retrying."
    }

    if (-not $Yes) {
        Write-Host "This will evict non-daemon workloads, cordon $NodeName, and stop $InstanceName." -ForegroundColor Yellow
        $answer = Read-Host "Type STOP to continue"
        if ($answer -cne "STOP") {
            Write-Host "Cancelled."
            return
        }
    }

    Write-Step "Pre-stop cluster checks"
    Invoke-Oc "whoami", "--request-timeout=30s"
    Invoke-Oc "get", "node", $NodeName
    Invoke-Oc "get", "mcp", "master", "-o", "wide"

    $drained = $false
    try {
        Write-Step "Draining and cordoning the SNO node"
        Invoke-Oc "adm", "drain", $NodeName,
            "--ignore-daemonsets", "--delete-emptydir-data", "--force",
            "--grace-period=60", "--timeout=10m"
        $drained = $true

        Write-Step "Stopping the GCP VM"
        Invoke-Gcloud "compute", "instances", "stop", $InstanceName,
            "--project=$ProjectId", "--zone=$Zone"

        Wait-Until -Description "VM state TERMINATED" -TimeoutSeconds 600 -Condition {
            (Get-VmStatus) -eq "TERMINATED"
        }

        Write-Host "`nSNO stopped cleanly. The node remains cordoned intentionally until the next start." -ForegroundColor Green
    }
    catch {
        if ($drained -and (Get-VmStatus) -eq "RUNNING") {
            Write-Host "Stop failed while the VM is still running; attempting to uncordon the node." -ForegroundColor Yellow
            try { Invoke-Oc "adm", "uncordon", $NodeName } catch { Write-Warning $_ }
        }
        throw
    }
}

function Start-Sno {
    $status = Get-VmStatus
    if ($status -eq "TERMINATED") {
        Write-Step "Starting the GCP VM"
        Invoke-Gcloud "compute", "instances", "start", $InstanceName,
            "--project=$ProjectId", "--zone=$Zone"
    }
    elseif ($status -ne "RUNNING") {
        throw "VM is in unexpected state '$status'. Wait for RUNNING or TERMINATED before retrying."
    }
    else {
        Write-Host "VM is already running; continuing with OpenShift recovery checks." -ForegroundColor Yellow
    }

    Wait-Until -Description "VM state RUNNING" -TimeoutSeconds 600 -Condition {
        (Get-VmStatus) -eq "RUNNING"
    }

    Write-Step "Waiting for the OpenShift API"
    Wait-Until -Description "OpenShift API authentication" -TimeoutSeconds 1200 -Condition {
        Test-Oc @("whoami", "--request-timeout=10s")
    }

    Write-Step "Uncordoning the SNO node"
    Invoke-Oc "adm", "uncordon", $NodeName

    Write-Step "Waiting for the node and MachineConfig pool"
    Invoke-Oc "wait", "node/$NodeName", "--for=condition=Ready", "--timeout=15m"
    Wait-Until -Description "master MachineConfigPool healthy" -TimeoutSeconds 900 -Condition {
        $raw = (& wsl.exe $WslOcPath --kubeconfig $WslKubeconfig get mcp master -o json)
        if ($LASTEXITCODE -ne 0) { return $false }
        try {
            $pool = (($raw -join "`n") | ConvertFrom-Json)
            $states = @{}
            foreach ($condition in $pool.status.conditions) {
                $states[$condition.type] = $condition.status
            }
            return (
                $states["Updated"] -eq "True" -and
                $states["Updating"] -eq "False" -and
                $states["Degraded"] -eq "False"
            )
        }
        catch {
            return $false
        }
    }

    Write-Step "Waiting for ingress"
    Invoke-Oc "rollout", "status", "deployment/router-default",
        "-n", "openshift-ingress", "--timeout=15m"

    if (Test-Oc @("get", "deployment", "sre-agent", "-n", "sre-uat")) {
        Write-Step "Waiting for the SRE Agent"
        Invoke-Oc "rollout", "status", "deployment/sre-agent",
            "-n", "sre-uat", "--timeout=10m"
    }

    if (Test-Oc @("get", "statefulset", "elasticsearch", "-n", "observability-lab")) {
        Write-Step "Waiting for Elasticsearch"
        Invoke-Oc "rollout", "status", "statefulset/elasticsearch",
            "-n", "observability-lab", "--timeout=15m"
    }

    if (Test-Oc @("get", "deployment", "kibana", "-n", "observability-lab")) {
        Write-Step "Waiting for Kibana"
        Invoke-Oc "rollout", "status", "deployment/kibana",
            "-n", "observability-lab", "--timeout=15m"
    }

    if (Test-Oc @("get", "deployment", "rca-demo-app", "-n", "rca-demo")) {
        Write-Step "Waiting for the RCA demo app and Vector sidecar"
        Invoke-Oc "rollout", "status", "deployment/rca-demo-app",
            "-n", "rca-demo", "--timeout=10m"
    }

    $externalIp = Get-VmExternalIp
    Write-Host "`nSNO started cleanly." -ForegroundColor Green
    Write-Host "External IP: $externalIp"
    Write-Host "Console: $ConsoleUrl"
    if (Test-Oc @("get", "route", "sre-agent-apps", "-n", "sre-uat")) {
        $agentHost = (& wsl.exe $WslOcPath --kubeconfig $WslKubeconfig `
            get route sre-agent-apps -n sre-uat -o jsonpath='{.spec.host}')
        Write-Host "SRE Agent: https://$agentHost"
    }
    if (Test-Oc @("get", "route", "kibana", "-n", "observability-lab")) {
        $kibanaHost = (& wsl.exe $WslOcPath --kubeconfig $WslKubeconfig `
            get route kibana -n observability-lab -o jsonpath='{.spec.host}')
        Write-Host "Kibana: https://$kibanaHost"
    }
    Write-Host "SSH from WSL: ssh -o IdentitiesOnly=yes -i $WslSshKey core@$externalIp"
    Write-Host "Run status: .\scripts\sno-vm.ps1 status"
}

Require-File $GcloudPath "Google Cloud CLI"
if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    throw "WSL is required but wsl.exe was not found."
}

switch ($Action.ToLowerInvariant()) {
    "status" { Show-Status }
    "stop"   { Stop-Sno }
    "start"  { Start-Sno }
}
