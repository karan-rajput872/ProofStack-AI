<#
.SYNOPSIS
  Qualify Irys Datachain mock workflow and offline tests (Phase Thirteen).
#>
param(
    [string]$JsonOut = ""
)

$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RepoRoot "backend"
$BackendPy = Join-Path $BackendDir ".venv\Scripts\python.exe"

Push-Location $BackendDir
$TestOut = (& $BackendPy -m pytest tests/test_irys_datachain.py -v 2>&1) -join "`n"
$Rc = $LASTEXITCODE
Pop-Location

$Status = if ($Rc -eq 0) { "PASS" } else { "FAIL" }
$Report = @{
    component = "irys_mock"
    status = $Status
    test_type = "mock_offline_unit_and_api"
    external_vs_mocked = "mocked"
    exit_code = $Rc
    timestamp = (Get-Date).ToString("o")
} | ConvertTo-Json -Depth 4

Write-Output "$Status -- Irys mock/offline qualification (pytest rc=$Rc)"
if ($JsonOut) {
    $dir = Split-Path -Parent $JsonOut
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    Set-Content -Path $JsonOut -Value $Report -Encoding ASCII
}
exit $Rc
