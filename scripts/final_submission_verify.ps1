<#
.SYNOPSIS
  ProofStack AI — Final Submission & Release Gate Verification Script (Read-Only / Non-Destructive).
  Supports Windows PowerShell 5.1. Never commits, pushes, deploys, runs production migrations,
  uploads to Irys, or funds wallets.
#>
param(
    [switch]$Quick,
    [switch]$NoNetwork,
    [switch]$SkipBuild,
    [switch]$SkipTests,
    [string]$JsonOut = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if (-not (Test-Path (Join-Path $RepoRoot "README.md")) -or -not (Test-Path (Join-Path $RepoRoot "backend"))) {
    Write-Output "FAIL: Run this script from the ProofStack-AI repository."
    exit 1
}

Push-Location $RepoRoot
$failures = 0
$results = @()

function Record-Check {
    param([string]$Name, [string]$Status, [string]$Detail)
    $script:results += [PSCustomObject]@{ Check = $Name; Status = $Status; Detail = $Detail }
    if ($Status -eq "FAIL") { $script:failures++ }
    Write-Output ("[{0}] {1}: {2}" -f $Status, $Name, $Detail)
}

try {
    # 1. Git & required files
    $branch = (git branch --show-current).Trim()
    $head = (git rev-parse --short HEAD).Trim()
    Record-Check "Git Branch & HEAD" "PASS" "$branch @ $head"

    $requiredFiles = @(
        "README.md", "LICENSE", "render.yaml", "frontend\vercel.json",
        "docs\API_REFERENCE.md", "docs\ARCHITECTURE.md", "docs\IRYS_INTEGRATION.md",
        "docs\SECURITY.md", "docs\CONTRIBUTING.md",
        "submission_assets\demo\storyboard.md", "submission_assets\demo\voiceover_script.md",
        "submission_assets\demo\recording_checklist.md", "submission_assets\demo\captions.srt"
    )
    $missing = $requiredFiles | Where-Object { -not (Test-Path (Join-Path $RepoRoot $_)) }
    if ($missing.Count -gt 0) {
        Record-Check "Required Files" "FAIL" ("Missing: " + ($missing -join ", "))
    } else {
        Record-Check "Required Files" "PASS" "$($requiredFiles.Count) files present"
    }

    # 2. Secret-ignore verification (never print secret values)
    git check-ignore -q backend\.env
    $beIgnored = ($LASTEXITCODE -eq 0)
    git check-ignore -q frontend\.env.local
    $feIgnored = ($LASTEXITCODE -eq 0)
    if ($beIgnored -and $feIgnored) {
        Record-Check "Secret Ignore Rules" "PASS" "backend/.env and frontend/.env.local are gitignored"
    } else {
        Record-Check "Secret Ignore Rules" "FAIL" ".env ignore check failed"
    }

    # 3. Alembic head
    $pyExe = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
    $alembicExe = Join-Path $RepoRoot "backend\.venv\Scripts\alembic.exe"
    if (Test-Path $alembicExe) {
        Push-Location (Join-Path $RepoRoot "backend")
        $heads = (& $alembicExe heads 2>&1) -join " "
        Pop-Location
        if ($heads -match "0010_phase_irys_composite_fk") {
            Record-Check "Alembic Head" "PASS" "0010_phase_irys_composite_fk"
        } else {
            Record-Check "Alembic Head" "FAIL" $heads
        }
    } else {
        Record-Check "Alembic Head" "SKIPPED" "backend/.venv/Scripts/alembic.exe not found"
    }

    # 4. Frontend checks
    Push-Location (Join-Path $RepoRoot "frontend")
    npm run lint | Out-Null
    Record-Check "Frontend ESLint" ($(if ($LASTEXITCODE -eq 0) { "PASS" } else { "FAIL" })) "eslint ."

    npm run typecheck | Out-Null
    Record-Check "Frontend TypeScript" ($(if ($LASTEXITCODE -eq 0) { "PASS" } else { "FAIL" })) "tsc --noEmit"

    if (-not $SkipTests) {
        npx vitest run | Out-Null
        Record-Check "Frontend Vitest" ($(if ($LASTEXITCODE -eq 0) { "PASS" } else { "FAIL" })) "npx vitest run"
    } else {
        Record-Check "Frontend Vitest" "SKIPPED" "-SkipTests specified"
    }

    if (-not $SkipBuild -and -not $Quick) {
        npm run build | Out-Null
        Record-Check "Frontend Build" ($(if ($LASTEXITCODE -eq 0) { "PASS" } else { "FAIL" })) "next build"
    } else {
        Record-Check "Frontend Build" "SKIPPED" "Skipped via flag"
    }
    Pop-Location

    # 5. Node Irys bridge & Backend pytest
    if (-not $SkipTests) {
        node --test (Join-Path $RepoRoot "backend\irys_bridge\test_bridge.mjs") | Out-Null
        Record-Check "Node Irys Bridge" ($(if ($LASTEXITCODE -eq 0) { "PASS" } else { "FAIL" })) "test_bridge.mjs"

        if (-not $Quick -and (Test-Path $pyExe)) {
            Push-Location (Join-Path $RepoRoot "backend")
            & $pyExe -m pytest -q | Out-Null
            Record-Check "Backend Pytest" ($(if ($LASTEXITCODE -eq 0) { "PASS" } else { "FAIL" })) "pytest -q"
            Pop-Location
        } elseif ($Quick -and (Test-Path $pyExe)) {
            Push-Location (Join-Path $RepoRoot "backend")
            & $pyExe -m pytest tests/test_app.py tests/test_phase5_deployment_readiness.py -q | Out-Null
            Record-Check "Backend Quick Pytest" ($(if ($LASTEXITCODE -eq 0) { "PASS" } else { "FAIL" })) "test_app + phase5"
            Pop-Location
        } else {
            Record-Check "Backend Pytest" "SKIPPED" "Python venv missing"
        }
    } else {
        Record-Check "Node & Backend Tests" "SKIPPED" "-SkipTests specified"
    }

    # 6. Production URL checks (read-only)
    if (-not $NoNetwork) {
        $feCode = curl.exe -sS -m 20 -o NUL -w "%{http_code}" "https://proofstack-ai-zeta.vercel.app/"
        Record-Check "Live Vercel Frontend" ($(if ($feCode -eq "200") { "PASS" } else { "FAIL" })) "HTTP $feCode"

        $beCode = curl.exe -sS -m 60 -o NUL -w "%{http_code}" "https://proofstack-ai-backend.onrender.com/api/v1/health/ready"
        Record-Check "Live Render Readiness" ($(if ($beCode -eq "200") { "PASS" } else { "FAIL" })) "HTTP $beCode"
    } else {
        Record-Check "Live Network Checks" "SKIPPED" "-NoNetwork specified"
    }

    Write-Output ""
    Write-Output "=== SUMMARY ==="
    $results | Format-Table -AutoSize
    $summaryObj = [PSCustomObject]@{
        branch = $branch
        head = $head
        final_verify = $(if ($failures -gt 0) { "FAIL" } else { "PASS" })
        failures = $failures
        checks = $results
    }
    Write-Output "=== JSON_SUMMARY ==="
    $jsonText = $summaryObj | ConvertTo-Json -Depth 4
    Write-Output $jsonText
    if ($JsonOut) {
        $outDir = Split-Path -Parent $JsonOut
        if ($outDir -and -not (Test-Path $outDir)) { New-Item -ItemType Directory -Path $outDir -Force | Out-Null }
        $jsonText | Set-Content -Path $JsonOut -Encoding UTF8
    }
    if ($failures -gt 0) {
        Write-Output "FINAL_VERIFY=FAIL (failures=$failures)"
        exit 1
    }
    Write-Output "FINAL_VERIFY=PASS"
    exit 0
}
finally {
    Pop-Location -ErrorAction SilentlyContinue
}
