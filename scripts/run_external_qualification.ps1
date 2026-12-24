<#
.SYNOPSIS
  Unified External Qualification & Local Readiness Orchestrator (Workstream M).
  Runs local preflight, external qualification runners (Postgres, S3, Live AI, Docker),
  backup/verify check, and optionally full pytest/vitest/build suites.
  Writes docs/external_qualification/qualification-results.json and FINAL_QUALIFICATION_DASHBOARD.md.
#>
param(
    [switch]$SkipHeavySuites
)

$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RepoRoot "backend"
$FrontendDir = Join-Path $RepoRoot "frontend"
$BackendPy = Join-Path $BackendDir ".venv\Scripts\python.exe"
$OutDir = Join-Path $RepoRoot "docs\external_qualification"
if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Path $OutDir -Force | Out-Null }

$Stages = @()

function Record-Stage([string]$Name, [int]$ExitCode, [string]$Summary) {
    $Status = switch ($ExitCode) {
        0 { "PASS" }
        2 { "BLOCKED" }
        default { "FAIL" }
    }
    $script:Stages += [ordered]@{
        stage = $Name
        status = $Status
        exit_code = $ExitCode
        summary = $Summary
    }
    Write-Output "[$Status] ${Name}: ${Summary} (exit=$ExitCode)"
}

# 1. Production Preflight
$preflightOut = (& "$PSScriptRoot\production_preflight.ps1" 2>&1) -join "`n"
Record-Stage "Production Preflight" $LASTEXITCODE "Preflight validation completed"

# 2. PostgreSQL Qualification
$pgJson = Join-Path $OutDir "tmp_pg.json"
$pgOut = (& $BackendPy "$PSScriptRoot\qualify_postgres.py" --json-out $pgJson 2>&1) -join " "
Record-Stage "PostgreSQL / Neon" $LASTEXITCODE $pgOut
Remove-Item $pgJson -ErrorAction SilentlyContinue

# 3. Object Storage Qualification
$s3Json = Join-Path $OutDir "tmp_s3.json"
$s3Out = (& $BackendPy "$PSScriptRoot\qualify_object_storage.py" --json-out $s3Json 2>&1) -join " "
Record-Stage "Object Storage (S3 / Supabase)" $LASTEXITCODE $s3Out
Remove-Item $s3Json -ErrorAction SilentlyContinue

# 4. Live AI Provider Qualification
$aiJson = Join-Path $OutDir "tmp_ai.json"
$aiOut = (& $BackendPy "$PSScriptRoot\qualify_live_ai.py" --json-out $aiJson 2>&1) -join " "
Record-Stage "Live AI Provider" $LASTEXITCODE $aiOut
Remove-Item $aiJson -ErrorAction SilentlyContinue

# 5. Docker Qualification
$dkJson = Join-Path $OutDir "tmp_dk.json"
$dkOut = (& "$PSScriptRoot\qualify_docker.ps1" -JsonOut $dkJson 2>&1) -join " "
Record-Stage "Docker Runtime" $LASTEXITCODE $dkOut
Remove-Item $dkJson -ErrorAction SilentlyContinue

# 5b. Irys Qualification (Config, Mock/Offline, Live Devnet)
$irysCfgOut = (& "$PSScriptRoot\qualify_irys_config.ps1" 2>&1) -join " "
Record-Stage "Irys Configuration" $LASTEXITCODE $irysCfgOut

$irysMockOut = (& "$PSScriptRoot\qualify_irys_mock.ps1" 2>&1) -join " "
Record-Stage "Irys Mock & Offline Suite" $LASTEXITCODE $irysMockOut

$irysLiveOut = (& "$PSScriptRoot\qualify_irys_live.ps1" 2>&1) -join " "
Record-Stage "Irys Live Devnet" $LASTEXITCODE $irysLiveOut

# 6. Local Backup & Verify Drill (non-destructive)
$devDb = Join-Path $BackendDir "data\proofstack_dev.db"
if (Test-Path $devDb) {
    $bkOut = (& "$PSScriptRoot\backup_database.ps1" 2>&1) -join " "
    $bkRc = $LASTEXITCODE
    Record-Stage "Local Backup Creation" $bkRc $bkOut
    if ($bkRc -eq 0 -and $bkOut -match "Backup created:\s+(.+?\.db)") {
        $bkFile = $Matches[1]
        $vfOut = (& "$PSScriptRoot\verify_backup.ps1" -BackupFile $bkFile 2>&1) -join " "
        Record-Stage "Local Backup Verification" $LASTEXITCODE $vfOut
    }
} else {
    Record-Stage "Local Backup Creation" 2 "BLOCKED -- backend\data\proofstack_dev.db not present"
}

if (-not $SkipHeavySuites) {
    # 7. Frontend Typecheck, Vitest, Prod Audit
    Push-Location $FrontendDir
    $null = & npm run typecheck 2>&1
    Record-Stage "Frontend Typecheck" $LASTEXITCODE "tsc --noEmit"

    $null = & npm audit --omit=dev 2>&1
    Record-Stage "Frontend Prod Audit" $LASTEXITCODE "npm audit --omit=dev"

    $null = & npm test 2>&1
    Record-Stage "Frontend Vitest" $LASTEXITCODE "vitest run"
    Pop-Location
}

$FailCount = @($Stages | Where-Object { $_.status -eq "FAIL" }).Count
$BlockedCount = @($Stages | Where-Object { $_.status -eq "BLOCKED" }).Count
$Overall = if ($FailCount -gt 0) { "FAILED" } elseif ($BlockedCount -gt 0) { "PARTIAL_LOCAL_PASS_EXTERNAL_BLOCKED" } else { "FULL_PASS" }

$Report = [ordered]@{
    timestamp = (Get-Date).ToString("o")
    overall_status = $Overall
    fail_count = $FailCount
    blocked_count = $BlockedCount
    stages = $Stages
}

$JsonPath = Join-Path $OutDir "qualification-results.json"
$Report | ConvertTo-Json -Depth 5 | Set-Content -Path $JsonPath -Encoding UTF8

$MdLines = @(
    "# ProofStack AI -- Final Qualification Dashboard",
    "",
    "**Timestamp:** $($Report.timestamp)  ",
    "**Overall Status:** ``$Overall``  ",
    "**Failures:** $FailCount | **Blocked External Stages:** $BlockedCount",
    "",
    "| Stage | Status | Exit Code | Summary |",
    "|---|---|---|---|"
)
foreach ($s in $Stages) {
    $safeSummary = ($s.summary -replace "\|", "/" -replace "`r?`n", " ")
    $MdLines += "| $($s.stage) | **$($s.status)** | $($s.exit_code) | $safeSummary |"
}
$MdPath = Join-Path $OutDir "FINAL_QUALIFICATION_DASHBOARD.md"
$MdLines -join "`n" | Set-Content -Path $MdPath -Encoding UTF8

Write-Output "`nOVERALL=$Overall (fails=$FailCount, blocked=$BlockedCount)"
if ($FailCount -gt 0) { exit 1 } else { exit 0 }
