# Shared OpenShift CLI helper for sandbox-test-workloads scripts.
# Resolves oc.exe when it is not on PATH (default: D:\Program\OC\oc.exe).

function Get-OcExecutable {
    param(
        [string]$OcPath = ""
    )

    if ($OcPath) {
        if (-not (Test-Path -LiteralPath $OcPath)) {
            throw "oc not found at: $OcPath"
        }
        return (Resolve-Path -LiteralPath $OcPath).Path
    }

    if ($env:OC_EXE -and (Test-Path -LiteralPath $env:OC_EXE)) {
        return (Resolve-Path -LiteralPath $env:OC_EXE).Path
    }

    $defaultOc = "D:\Program\OC\oc.exe"
    if (Test-Path -LiteralPath $defaultOc) {
        return (Resolve-Path -LiteralPath $defaultOc).Path
    }

    $onPath = Get-Command oc -ErrorAction SilentlyContinue
    if ($onPath) {
        return $onPath.Source
    }

    throw @"
OpenShift CLI (oc) not found.

Set one of:
  - Parameter:  -OcPath 'D:\Program\OC\oc.exe'
  - Env var:    `$env:OC_EXE = 'D:\Program\OC\oc.exe'
  - PATH:       add D:\Program\OC to your user PATH

Default checked: $defaultOc
"@
}

function Invoke-Oc {
    param(
        [Parameter(Mandatory = $true)]
        [string[]]$OcArgs,

        [string]$OcPath = ""
    )

    $exe = Get-OcExecutable -OcPath $OcPath
    & $exe @OcArgs
    if ($LASTEXITCODE -ne 0) {
        throw "oc failed (exit $LASTEXITCODE): oc $($OcArgs -join ' ')"
    }
}

function Get-SandboxScriptDir {
    return $PSScriptRoot
}
