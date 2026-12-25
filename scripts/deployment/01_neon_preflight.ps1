<#
.SYNOPSIS
  Stage A (Read-Only): Neon PostgreSQL Preflight Inspection.
  Prompts securely for DATABASE_URL, runs read-only checks, never prints/saves secrets,
  and restores the original environment in a finally block.
#>
param(
    [switch]$UseCurrentEnv
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$PythonExe = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
$ProbeScript = Join-Path $PSScriptRoot "_neon_probe.py"

if (-not (Test-Path $PythonExe)) {
    Write-Output "NEON_CONNECTION_BLOCKED: Python virtualenv not found at $PythonExe"
    exit 2
}

function ConvertFrom-SecureStringPlain {
    param([Parameter(Mandatory = $true)][System.Security.SecureString]$SecureValue)
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecureValue)
    try {
        return [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
    }
    finally {
        [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    }
}

$hadOriginal = Test-Path Env:DATABASE_URL
$originalValue = if ($hadOriginal) { $env:DATABASE_URL } else { $null }
$plainUrl = $null

try {
    if ($UseCurrentEnv) {
        if (-not ($env:DATABASE_URL -and $env:DATABASE_URL.Trim())) {
            Write-Output "NEON_CONNECTION_BLOCKED: DATABASE_URL is not set in the current process environment."
            exit 2
        }
    }
    else {
        $secureInput = Read-Host "Enter Neon PostgreSQL connection string (input hidden)" -AsSecureString
        $plainUrl = ConvertFrom-SecureStringPlain -SecureValue $secureInput
        if (-not ($plainUrl -and $plainUrl.Trim())) {
            Write-Output "NEON_CONNECTION_BLOCKED: Empty connection string provided."
            exit 2
        }
        $env:DATABASE_URL = $plainUrl.Trim()
    }

    & $PythonExe $ProbeScript --mode preflight
    exit $LASTEXITCODE
}
finally {
    $plainUrl = $null
    if ($hadOriginal) {
        $env:DATABASE_URL = $originalValue
    }
    else {
        Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
    }
}
