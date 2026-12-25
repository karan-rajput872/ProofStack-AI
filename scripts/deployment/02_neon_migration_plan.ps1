<#
.SYNOPSIS
  Stage A (Planning Only): Neon PostgreSQL Alembic Migration Plan.
  Verifies PostgreSQL dialect, Alembic chain, current revision, and backup confirmation
  without executing any DDL/DML or modifying database state.
#>
param(
    [switch]$UseCurrentEnv,
    [switch]$BackupConfirmed
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$PythonExe = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
$ProbeScript = Join-Path $PSScriptRoot "_neon_probe.py"

if (-not (Test-Path $PythonExe)) {
    Write-Output "STOPPED: Python virtualenv not found at $PythonExe"
    exit 2
}

if (-not $BackupConfirmed) {
    $backupAnswer = Read-Host "Confirm a Neon backup or recovery branch exists before planning (type YES)"
    if ($backupAnswer -ne "YES") {
        Write-Output "STOPPED: Backup or recovery point was not confirmed. Aborting migration plan."
        exit 2
    }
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
            Write-Output "STOPPED: DATABASE_URL is not set in the current process environment."
            exit 2
        }
    }
    else {
        $secureInput = Read-Host "Enter Neon PostgreSQL connection string (input hidden)" -AsSecureString
        $plainUrl = ConvertFrom-SecureStringPlain -SecureValue $secureInput
        if (-not ($plainUrl -and $plainUrl.Trim())) {
            Write-Output "STOPPED: Empty connection string provided."
            exit 2
        }
        $env:DATABASE_URL = $plainUrl.Trim()
    }

    & $PythonExe $ProbeScript --mode plan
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
