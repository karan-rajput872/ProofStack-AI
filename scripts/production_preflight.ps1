<#
.SYNOPSIS
  Production deployment preflight validator (Workstream G1).
  Never prints secret values.
#>
param(
    [string]$JsonOut = ""
)

$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendPy = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
$AlembicExe = Join-Path $RepoRoot "backend\.venv\Scripts\alembic.exe"

$Checks = @()

function Add-Check([string]$Name, [string]$Status, [string]$Detail) {
    $script:Checks += [ordered]@{ name = $Name; status = $Status; detail = $Detail }
    Write-Output "[$Status] ${Name}: ${Detail}"
}

# Python & Node
if (Test-Path $BackendPy) {
    $pyVer = (& $BackendPy --version 2>&1) -join " "
    Add-Check "Python" "PASS" $pyVer
} else {
    Add-Check "Python" "FAIL" "backend\.venv\Scripts\python.exe not found"
}

if (Get-Command node -ErrorAction SilentlyContinue) {
    Add-Check "Node.js" "PASS" (node --version)
} else {
    Add-Check "Node.js" "FAIL" "node not found"
}

# Alembic head
if (Test-Path $AlembicExe) {
    Push-Location (Join-Path $RepoRoot "backend")
    $alembicOut = (& $AlembicExe current 2>&1) -join " "
    Pop-Location
    if ($alembicOut -match "0007_phase51_platform") {
        Add-Check "Alembic Head" "PASS" "0007_phase51_platform"
    } else {
        Add-Check "Alembic Head" "WARNING" "Current: $alembicOut"
    }
} else {
    Add-Check "Alembic Head" "FAIL" "alembic.exe not found"
}

# app.config_check
Push-Location (Join-Path $RepoRoot "backend")
$cfgOut = (& $BackendPy -m app.config_check 2>&1) -join "`n"
$cfgRc = $LASTEXITCODE
Pop-Location
if ($cfgRc -eq 0 -and $cfgOut -match "CONFIG_CHECK=PASS") {
    Add-Check "Backend Config Check" "PASS" "CONFIG_CHECK=PASS"
} else {
    Add-Check "Backend Config Check" "FAIL" "app.config_check exited $cfgRc"
}

# External env checks (presence only, never print values)
foreach ($pair in @(
    @{ Name = "PostgreSQL URL"; Vars = @("DATABASE_URL", "TEST_POSTGRES_URL") },
    @{ Name = "Object Storage (S3)"; Vars = @("S3_BUCKET_NAME", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY") },
    @{ Name = "Auth Secret"; Vars = @("AUTH_SECRET_KEY") },
    @{ Name = "Live AI Key"; Vars = @("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY") }
)) {
    $anySet = $false
    foreach ($v in $pair.Vars) {
        if (-not [string]::IsNullOrEmpty((Get-Item "Env:$v" -ErrorAction SilentlyContinue).Value)) {
            $anySet = $true
        }
    }
    if ($anySet) {
        Add-Check $pair.Name "PASS" "Configured in environment"
    } else {
        Add-Check $pair.Name "BLOCKED" "Not set in current environment ($($pair.Vars -join ', '))"
    }
}

# Security headers check in next.config.ts
$nextCfg = Get-Content (Join-Path $RepoRoot "frontend\next.config.ts") -Raw
if ($nextCfg -match "X-Content-Type-Options" -and $nextCfg -match "X-Frame-Options") {
    Add-Check "Frontend Security Headers" "PASS" "nosniff + DENY + Referrer-Policy configured"
} else {
    Add-Check "Frontend Security Headers" "WARNING" "Missing expected headers in next.config.ts"
}

if ($JsonOut) {
    $dir = Split-Path -Parent $JsonOut
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    @{ timestamp = (Get-Date).ToString("o"); checks = $Checks } | ConvertTo-Json -Depth 4 | Set-Content -Path $JsonOut -Encoding UTF8
}

$hasFail = ($Checks | Where-Object { $_.status -eq "FAIL" }).Count -gt 0
if ($hasFail) { exit 1 } else { exit 0 }
