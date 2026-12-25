<#
.SYNOPSIS
  Stage A (Explicitly Gated Execution): Apply Alembic Migrations to Neon PostgreSQL.
  Refuses to run unless -AuthorizeProductionMigration is explicitly passed.
  Never retries failed migrations, never auto-stamps, and never prints credentials.
#>
param(
    [switch]$AuthorizeProductionMigration,
    [switch]$UseCurrentEnv
)

$ErrorActionPreference = "Stop"

if (-not $AuthorizeProductionMigration) {
    Write-Output "REFUSED: Production migration requires the explicit -AuthorizeProductionMigration switch."
    exit 2
}

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$BackendDir = Join-Path $RepoRoot "backend"
$PythonExe = Join-Path $BackendDir ".venv\Scripts\python.exe"
$AlembicExe = Join-Path $BackendDir ".venv\Scripts\alembic.exe"
$ProbeScript = Join-Path $PSScriptRoot "_neon_probe.py"
$ExpectedHead = "0010_phase_irys_composite_fk"

if (-not (Test-Path $PythonExe) -or -not (Test-Path $AlembicExe)) {
    Write-Output "ABORTED: Backend Python/Alembic virtualenv executables not found."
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
            Write-Output "ABORTED: DATABASE_URL is not set in the current process environment."
            exit 2
        }
    }
    else {
        $secureInput = Read-Host "Enter Neon PostgreSQL connection string (input hidden)" -AsSecureString
        $plainUrl = ConvertFrom-SecureStringPlain -SecureValue $secureInput
        if (-not ($plainUrl -and $plainUrl.Trim())) {
            Write-Output "ABORTED: Empty connection string provided."
            exit 2
        }
        $env:DATABASE_URL = $plainUrl.Trim()
    }

    $planJson = & $PythonExe $ProbeScript --mode plan
    $planExit = $LASTEXITCODE
    if ($planExit -ne 0) {
        Write-Output $planJson
        Write-Output "ABORTED: Pre-migration plan verification failed (exit $planExit)."
        exit 1
    }

    $plan = $planJson | ConvertFrom-Json
    Write-Output "Target Database : $($plan.database) (schema: $($plan.schema))"
    Write-Output "Current Revision: $($plan.current_revision)"
    Write-Output "Target Revision : $($plan.expected_head)"
    Write-Output "Pending Count   : $($plan.pending_revisions.Count)"

    if ($plan.status -eq "UP_TO_DATE") {
        Write-Output "PASS: Database is already at $ExpectedHead. No migration executed."
        exit 0
    }

    $confirm = Read-Host "Type APPLY_MIGRATION to confirm production database '$($plan.database)' and recovery point are verified"
    if ($confirm -ne "APPLY_MIGRATION") {
        Write-Output "ABORTED: User did not confirm APPLY_MIGRATION."
        exit 2
    }

    Push-Location $BackendDir
    try {
        & $AlembicExe upgrade head
        if ($LASTEXITCODE -ne 0) {
            Write-Output "FAILED: alembic upgrade head exited with $LASTEXITCODE. Do not retry blindly; inspect database state."
            exit $LASTEXITCODE
        }

        $currentOut = & $AlembicExe current
        if ($LASTEXITCODE -ne 0) {
            Write-Output "FAILED: alembic current exited with $LASTEXITCODE."
            exit $LASTEXITCODE
        }
        Write-Output $currentOut
        if (-not ($currentOut -match [regex]::Escape($ExpectedHead))) {
            Write-Output "FAILED: Final Alembic revision does not match expected head '$ExpectedHead'."
            exit 1
        }
    }
    finally {
        Pop-Location
    }

    Write-Output "PASS: Neon PostgreSQL migrated and verified at $ExpectedHead."
    exit 0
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
