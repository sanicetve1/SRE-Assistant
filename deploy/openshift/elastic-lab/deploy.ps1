[CmdletBinding()]
param(
    [string]$OcPath = "D:\Program\OC\oc.exe",
    [string]$Context = "default/api-sno-ocpsan-com:6443/santosh-admin"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

function Invoke-Oc {
    & $OcPath --context=$Context @args
    if ($LASTEXITCODE -ne 0) { throw "oc command failed with exit code $LASTEXITCODE" }
}

function New-Password([int]$Length = 32) {
    $bytes = New-Object byte[] $Length
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return ([Convert]::ToBase64String($bytes)).Replace("/", "A").Replace("+", "B").TrimEnd("=")
}

function Get-SecretPassword([string]$Namespace, [string]$Name, [string]$Key) {
    $previous = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        $encoded = & $OcPath --context=$Context -n $Namespace get secret $Name `
            -o "jsonpath={.data.$Key}" 2>$null
        if ($LASTEXITCODE -eq 0 -and $encoded) {
            return [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($encoded))
        }
        return $null
    }
    finally { $ErrorActionPreference = $previous }
}

function Invoke-EsJson([string]$Method, [string]$Path, [string]$Body) {
    $Body | & $OcPath --context=$Context -n observability-lab exec -i `
        elasticsearch-0 -c elasticsearch -- curl -fsS -u "elastic:$elasticPassword" `
        -H "Content-Type: application/json" -X $Method `
        "http://localhost:9200$Path" --data-binary "@-"
    if ($LASTEXITCODE -ne 0) { throw "Elasticsearch API request failed with exit code $LASTEXITCODE" }
}

Write-Host "Applying namespaces, storage, and Elasticsearch..." -ForegroundColor Cyan
Invoke-Oc apply -f (Join-Path $root "01-foundation.yaml")
Invoke-Oc adm policy add-scc-to-user anyuid -z elasticsearch -n observability-lab

$elasticPassword = Get-SecretPassword observability-lab elastic-bootstrap elastic-password
if (-not $elasticPassword) { $elasticPassword = New-Password }
$kibanaPassword = Get-SecretPassword observability-lab kibana-es-auth password
if (-not $kibanaPassword) { $kibanaPassword = New-Password }
$vectorPassword = Get-SecretPassword rca-demo vector-es-auth password
if (-not $vectorPassword) { $vectorPassword = New-Password }
$rcaPassword = Get-SecretPassword sre-uat sre-agent-elk ELK_PASSWORD
if (-not $rcaPassword) { $rcaPassword = New-Password }

Invoke-Oc -n observability-lab create secret generic elastic-bootstrap `
    --from-literal="elastic-password=$elasticPassword" `
    --dry-run=client -o yaml | & $OcPath --context=$Context apply -f -
if ($LASTEXITCODE -ne 0) { throw "failed to create elastic-bootstrap Secret" }

Invoke-Oc -n observability-lab rollout status statefulset/elasticsearch --timeout=15m

Write-Host "Waiting for authenticated Elasticsearch health..." -ForegroundColor Cyan
$deadline = (Get-Date).AddMinutes(10)
do {
    $health = & $OcPath --context=$Context -n observability-lab exec elasticsearch-0 -c elasticsearch -- `
        curl -fsS -u "elastic:$elasticPassword" http://localhost:9200/_cluster/health 2>$null
    if ($LASTEXITCODE -eq 0) { break }
    Start-Sleep -Seconds 10
} while ((Get-Date) -lt $deadline)
if ($LASTEXITCODE -ne 0) { throw "Elasticsearch did not become healthy" }

Write-Host "Creating scoped Elasticsearch users..." -ForegroundColor Cyan
$kibanaBody = @{ password = $kibanaPassword } | ConvertTo-Json -Compress
Invoke-EsJson POST "/_security/user/kibana_system/_password" $kibanaBody

$writerRole = @{
    cluster = @("monitor")
    indices = @(@{ names = @("app-logs-*"); privileges = @("auto_configure", "create_index", "create", "index", "write") })
} | ConvertTo-Json -Depth 8 -Compress
Invoke-EsJson PUT "/_security/role/rca_log_writer" $writerRole

$readerRole = @{
    cluster = @("monitor")
    indices = @(@{ names = @("app-logs-*"); privileges = @("read", "view_index_metadata") })
} | ConvertTo-Json -Depth 8 -Compress
Invoke-EsJson PUT "/_security/role/rca_log_reader" $readerRole

$vectorUser = @{ password = $vectorPassword; roles = @("rca_log_writer") } | ConvertTo-Json -Compress
Invoke-EsJson PUT "/_security/user/vector_writer" $vectorUser

$rcaUser = @{ password = $rcaPassword; roles = @("rca_log_reader") } | ConvertTo-Json -Compress
Invoke-EsJson PUT "/_security/user/rca_reader" $rcaUser

Invoke-Oc -n observability-lab create secret generic kibana-es-auth `
    --from-literal="password=$kibanaPassword" --dry-run=client -o yaml | `
    & $OcPath --context=$Context apply -f -
Invoke-Oc -n rca-demo create secret generic vector-es-auth `
    --from-literal="username=vector_writer" --from-literal="password=$vectorPassword" `
    --dry-run=client -o yaml | & $OcPath --context=$Context apply -f -
Invoke-Oc -n sre-uat create secret generic sre-agent-elk `
    --from-literal="ELK_USERNAME=rca_reader" --from-literal="ELK_PASSWORD=$rcaPassword" `
    --dry-run=client -o yaml | & $OcPath --context=$Context apply -f -

$appsDomain = (& $OcPath --context=$Context get ingresses.config.openshift.io cluster `
    -o jsonpath='{.spec.domain}')
if ($LASTEXITCODE -ne 0 -or -not $appsDomain) { throw "OpenShift ingress domain is unavailable" }
$routeHost = "kibana-observability-lab.$appsDomain"
$publicUrl = "https://$routeHost"
Invoke-Oc -n observability-lab create configmap kibana-public-url `
    --from-literal="url=$publicUrl" --dry-run=client -o yaml | `
    & $OcPath --context=$Context apply -f -

Invoke-Oc apply -f (Join-Path $root "02-services.yaml")
Invoke-Oc apply -f (Join-Path $root "03-demo-app.yaml")
Invoke-Oc apply -f (Join-Path $root "04-sre-agent-access.yaml")
Invoke-Oc -n rca-demo rollout restart deployment/rca-demo-app
Invoke-Oc -n observability-lab rollout status deployment/kibana --timeout=15m
Invoke-Oc -n rca-demo rollout status deployment/rca-demo-app --timeout=5m

Write-Host "Configuring SRE Agent ELK connection..." -ForegroundColor Cyan
Invoke-Oc -n sre-uat set data configmap/sre-agent-config `
    WATCH_NAMESPACES=sre-uat,rca-demo `
    RCA_DETECT_ENABLED=true `
    ELK_URL=http://elasticsearch.observability-lab.svc:9200 `
    ELK_INDEX_DEFAULT=app-logs-* `
    ELK_INDEX_ALLOWLIST=app-logs-* `
    ELK_VERIFY_SSL=false `
    ELK_KIBANA_URL=$publicUrl
Invoke-Oc -n sre-uat set env deployment/sre-agent --from=secret/sre-agent-elk

Write-Host "Waiting for demo logs to arrive..." -ForegroundColor Cyan
Start-Sleep -Seconds 20
$count = & $OcPath --context=$Context -n observability-lab exec elasticsearch-0 -c elasticsearch -- `
    curl -fsS -u "elastic:$elasticPassword" 'http://localhost:9200/app-logs-*/_count'
if ($LASTEXITCODE -ne 0) { throw "Demo logs were not queryable" }

Write-Host "`nElastic lab deployed." -ForegroundColor Green
Write-Host "Kibana: $publicUrl"
Write-Host "Demo namespace: rca-demo"
Write-Host "Log count response: $count"
Write-Host "Run .\configure-kibana.ps1 next to create the data view and dashboard."
