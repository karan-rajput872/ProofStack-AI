<#
.SYNOPSIS
  Qualify Irys Datachain backend configuration (Phase Thirteen).
  Returns exit code: 0 = READY, 1 = FAIL, 2 = DISABLED/NOT_CONFIGURED/BLOCKED.
#>
param(
    [string]$JsonOut = ""
)

$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendPy = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"

$PyCode = @"
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path('backend').resolve()))
from app.core.config import Settings
from app.integrations.irys_sdk_adapter import NodeIrysSdkAdapter
r = NodeIrysSdkAdapter(Settings()).readiness()
out = {
    'component': 'irys_config',
    'status': 'PASS' if r.status == 'READY' else ('FAIL' if r.status == 'ERROR' else 'BLOCKED'),
    'irys_status': r.status,
    'network': r.network,
    'sdk_available': r.sdk_available,
    'wallet_configured': r.wallet_configured,
    'detail': r.detail,
}
print(json.dumps(out, indent=2))
sys.exit(0 if out['status'] == 'PASS' else 2)
"@

Push-Location $RepoRoot
$Out = (& $BackendPy -c $PyCode 2>&1) -join "`n"
$Rc = $LASTEXITCODE
Pop-Location

Write-Output $Out
if ($JsonOut) {
    $dir = Split-Path -Parent $JsonOut
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    Set-Content -Path $JsonOut -Value $Out -Encoding ASCII
}
exit $Rc
