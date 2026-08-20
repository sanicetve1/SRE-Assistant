[CmdletBinding()]
param(
    [string]$OcPath = "D:\Program\OC\oc.exe",
    [string]$Context = "default/api-sno-ocpsan-com:6443/santosh-admin"
)

$ErrorActionPreference = "Stop"

function Get-SecretValue([string]$Name, [string]$Key) {
    $encoded = & $OcPath --context=$Context -n observability-lab get secret $Name `
        -o "jsonpath={.data.$Key}"
    if ($LASTEXITCODE -ne 0 -or -not $encoded) { throw "Secret $Name/$Key is unavailable" }
    return [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($encoded))
}

function Invoke-KibanaJson(
    [string]$Method,
    [string]$Path,
    [string]$Body,
    [int[]]$AllowedStatus = @(200)
) {
    $payloadPath = [IO.Path]::GetTempFileName()
    $responsePath = [IO.Path]::GetTempFileName()
    try {
        [IO.File]::WriteAllText($payloadPath, $Body, [Text.UTF8Encoding]::new($false))
        $status = & curl.exe -k -sS -o $responsePath -w '%{http_code}' `
            -u "elastic:$elasticPassword" -H 'kbn-xsrf: rca-lab' `
            -H 'Content-Type: application/json' -X $Method `
            --data-binary "@$payloadPath" "$base$Path"
        if ($LASTEXITCODE -ne 0 -or [int]$status -notin $AllowedStatus) {
            $detail = [IO.File]::ReadAllText($responsePath)
            throw "Kibana API $Path failed with HTTP $status`: $detail"
        }
        return [IO.File]::ReadAllText($responsePath)
    }
    finally {
        Remove-Item -LiteralPath $payloadPath, $responsePath -Force -ErrorAction SilentlyContinue
    }
}

$elasticPassword = Get-SecretValue "elastic-bootstrap" "elastic-password"
$routeHost = & $OcPath --context=$Context -n observability-lab get route kibana -o jsonpath='{.spec.host}'
if ($LASTEXITCODE -ne 0 -or -not $routeHost) { throw "Kibana route is unavailable" }
$base = "https://$routeHost"

Write-Host "Waiting for Kibana API..." -ForegroundColor Cyan
$deadline = (Get-Date).AddMinutes(5)
do {
    $status = & curl.exe -k -sS -o NUL -w '%{http_code}' -u "elastic:$elasticPassword" "$base/api/status"
    if ($LASTEXITCODE -eq 0 -and $status -eq "200") { break }
    Start-Sleep -Seconds 10
} while ((Get-Date) -lt $deadline)
if ($status -ne "200") { throw "Kibana did not become available" }

$dataView = @{
    data_view = @{
        id = "rca-demo-logs"
        title = "app-logs-*"
        name = "RCA Demo Logs"
        timeFieldName = "@timestamp"
        allowNoIndex = $true
    }
} | ConvertTo-Json -Depth 6
Invoke-KibanaJson POST "/api/data_views/data_view" $dataView @(200, 409) | Out-Null

$searchSource = @{
    query = @{ language = "kuery"; query = "namespace : rca-demo" }
    filter = @()
    highlightAll = $true
    version = $true
} | ConvertTo-Json -Depth 8 -Compress
$searchBody = @{
    attributes = @{
        title = "RCA Demo Error Logs"
        description = "Recent logs collected from the rca-demo namespace"
        columns = @("@timestamp", "app", "pod", "message")
        sort = @(@("@timestamp", "desc"))
        kibanaSavedObjectMeta = @{ searchSourceJSON = $searchSource }
    }
    references = @(@{ name = "kibanaSavedObjectMeta.searchSourceJSON.index"; type = "index-pattern"; id = "rca-demo-logs" })
} | ConvertTo-Json -Depth 12
Invoke-KibanaJson POST "/api/saved_objects/search/rca-demo-errors?overwrite=true" $searchBody | Out-Null

$panels = @(@{
    version = "8.15.0"
    type = "search"
    gridData = @{ x = 0; y = 0; w = 48; h = 22; i = "1" }
    panelIndex = "1"
    embeddableConfig = @{}
    panelRefName = "panel_1"
}) | ConvertTo-Json -Depth 8 -Compress
$dashboardBody = @{
    attributes = @{
        title = "RCA Demo - Application Logs"
        description = "Application logs used by the OCP-Agent RCA lab"
        panelsJSON = $panels
        optionsJSON = '{"useMargins":true,"syncColors":false,"syncCursor":true,"syncTooltips":false,"hidePanelTitles":false}'
        timeRestore = $true
        timeFrom = "now-15m"
        timeTo = "now"
        refreshInterval = @{ pause = $false; value = 10000 }
        kibanaSavedObjectMeta = @{ searchSourceJSON = '{"query":{"language":"kuery","query":""},"filter":[]}' }
    }
    references = @(@{ name = "panel_1"; type = "search"; id = "rca-demo-errors" })
} | ConvertTo-Json -Depth 12
Invoke-KibanaJson POST "/api/saved_objects/dashboard/rca-demo-dashboard?overwrite=true" $dashboardBody | Out-Null

Write-Host "Kibana data view and dashboard created." -ForegroundColor Green
Write-Host "Dashboard: $base/app/dashboards#/view/rca-demo-dashboard"
