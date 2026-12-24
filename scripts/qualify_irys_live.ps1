<#
.SYNOPSIS
  Qualify Irys Devnet readiness, RPC preflight, funding, prepare-only, or authorized synthetic upload.
  Modes: -PreflightOnly, -ReadinessOnly, -FundingCheck, -PrepareOnly, -AuthorizeDevnetUpload.
  Never prints secrets or RPC URLs.
  Exit codes: 0 = PASS, 1 = FAIL, 2 = BLOCKED, 3 = UNKNOWN_OUTCOME.
#>
param(
    [switch]$AuthorizeDevnetUpload,
    [switch]$AuthorizeDevnetFunding,
    [switch]$PreflightOnly,
    [switch]$ReadinessOnly,
    [switch]$FundingCheck,
    [switch]$FundingDryRun,
    [switch]$InspectFundingState,
    [switch]$ReconcileFundingState,
    [switch]$PrepareOnly,
    [switch]$InspectState,
    [switch]$RecoverState,
    [string]$JsonOut = ""
)

$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendPy = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"

function Write-ResultAndExit([string]$Text, [int]$Code) {
    Write-Output $Text
    if ($JsonOut) {
        $dir = Split-Path -Parent $JsonOut
        if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
        Set-Content -Path $JsonOut -Value $Text -Encoding ASCII
    }
    exit $Code
}

$SelectedModes = @($AuthorizeDevnetUpload, $AuthorizeDevnetFunding, $PreflightOnly, $ReadinessOnly, $FundingCheck, $FundingDryRun, $InspectFundingState, $ReconcileFundingState, $PrepareOnly, $InspectState, $RecoverState) | Where-Object { $_ }
if ($SelectedModes.Count -gt 1) {
    $Out = @{
        component = "irys_live"
        status = "FAIL"
        reason = "FAIL -- Specify only one mode switch."
        transaction_submitted = $false
        timestamp = (Get-Date).ToString("o")
    } | ConvertTo-Json -Depth 4
    Write-ResultAndExit $Out 1
}

if ($SelectedModes.Count -eq 0) {
    $Out = @{
        component = "irys_live"
        status = "BLOCKED"
        reason = "BLOCKED -- Explicit -AuthorizeDevnetUpload flag is required before submitting a real Irys Devnet transaction."
        transaction_submitted = $false
        timestamp = (Get-Date).ToString("o")
    } | ConvertTo-Json -Depth 4
    Write-ResultAndExit $Out 2
}

if ($PreflightOnly) {
    $PyCode = @"
import json, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path('backend').resolve()))
from app.core.config import Settings
from app.integrations.irys_sdk_adapter import NodeIrysSdkAdapter

cfg = Settings()
ok, status, detail = NodeIrysSdkAdapter(cfg).probe_rpc_status()
out = {
    'component': 'irys_live_preflight',
    'status': status,
    'network': cfg.irys_network,
    'token': cfg.irys_token,
    'rpc': detail,
    'transaction_submitted': False,
    'upload_performed': False,
    'timestamp': datetime.now(timezone.utc).isoformat(),
}
print(json.dumps(out, indent=2))
sys.exit(0 if status == 'PASS' else (2 if status == 'BLOCKED' else 1))
"@
    Push-Location $RepoRoot
    try {
        $Out = (& $BackendPy -c $PyCode 2>&1) -join "`n"
        $Rc = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    Write-ResultAndExit $Out $Rc
}

if ($ReadinessOnly) {
    $PyCode = @"
import json, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path('backend').resolve()))
from app.core.config import Settings
from app.integrations.irys_sdk_adapter import NodeIrysSdkAdapter

cfg = Settings()
r = NodeIrysSdkAdapter(cfg).readiness()
out = {
    'component': 'irys_readiness',
    'status': 'PASS' if r.status == 'READY' else ('FAIL' if r.status == 'INVALID_CONFIG' else 'BLOCKED'),
    'irys_status': r.status,
    'wallet_status': r.wallet_status,
    'funding_status': r.funding_status,
    'rpc_configured': r.rpc_configured,
    'network': r.network,
    'token': r.token,
    'detail': r.detail,
    'transaction_submitted': False,
    'upload_performed': False,
    'timestamp': datetime.now(timezone.utc).isoformat(),
}
print(json.dumps(out, indent=2))
sys.exit(0 if out['status'] == 'PASS' else (1 if out['status'] == 'FAIL' else 2))
"@
    Push-Location $RepoRoot
    try {
        $Out = (& $BackendPy -c $PyCode 2>&1) -join "`n"
        $Rc = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    Write-ResultAndExit $Out $Rc
}

if ($FundingDryRun) {
    $PyCode = @"
import json, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path('backend').resolve()))
from app.core.config import Settings
from app.integrations.irys_sdk_adapter import NodeIrysSdkAdapter, build_synthetic_qualification_payload

cfg = Settings()
_, raw, _ = build_synthetic_qualification_payload('proofstack-devnet-qual-v1')
res = NodeIrysSdkAdapter(cfg).dry_run_devnet_funding(payload_bytes=len(raw))
res['component'] = 'irys_funding_dry_run'
res['timestamp'] = datetime.now(timezone.utc).isoformat()
print(json.dumps(res, indent=2))
sys.exit(int(res.get('exit_code', 1)))
"@
    Push-Location $RepoRoot
    try {
        $Out = (& $BackendPy -c $PyCode 2>&1) -join "`n"
        $Rc = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    Write-ResultAndExit $Out $Rc
}

if ($InspectFundingState) {
    $PyCode = @"
import json, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path('backend').resolve()))
from app.integrations.irys_funding_state import inspect_funding_state

st = inspect_funding_state()
out = {
    'component': 'irys_funding_state',
    'status': 'PASS',
    'stage': 'READ_ONLY_VERIFY',
    'state': st,
    'transaction_submitted': False,
    'upload_performed': False,
    'timestamp': datetime.now(timezone.utc).isoformat(),
}
print(json.dumps(out, indent=2))
sys.exit(0)
"@
    Push-Location $RepoRoot
    try {
        $Out = (& $BackendPy -c $PyCode 2>&1) -join "`n"
        $Rc = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    Write-ResultAndExit $Out $Rc
}

if ($ReconcileFundingState) {
    # Recovery-only reconciliation: never creates or broadcasts a new ETH transfer
    $PyCode = @"
import json, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path('backend').resolve()))
from app.integrations.irys_funding_state import inspect_funding_state

st = inspect_funding_state()
cur = st.get('current') or {}
out = {
    'component': 'irys_funding_reconcile',
    'status': 'PASS' if not cur or cur.get('status') in ('FUNDED', 'FUNDING_CONFIRMED', 'FUNDING_NOT_REQUIRED') else 'BLOCKED',
    'stage': 'RECONCILE_ONLY',
    'state': st,
    'transaction_submitted': False,
    'upload_performed': False,
    'timestamp': datetime.now(timezone.utc).isoformat(),
}
print(json.dumps(out, indent=2))
sys.exit(0 if out['status'] == 'PASS' else 3)
"@
    Push-Location $RepoRoot
    try {
        $Out = (& $BackendPy -c $PyCode 2>&1) -join "`n"
        $Rc = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    Write-ResultAndExit $Out $Rc
}

if ($AuthorizeDevnetFunding) {
    # Hard execution lock: never broadcasts during implementation/qualification
    $PyCode = @"
import json, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path('backend').resolve()))
from app.core.config import Settings
from app.integrations.irys_sdk_adapter import NodeIrysSdkAdapter, build_synthetic_qualification_payload

cfg = Settings()
_, raw, _ = build_synthetic_qualification_payload('proofstack-devnet-qual-v1')
res = NodeIrysSdkAdapter(cfg).execute_devnet_funding(
    payload_bytes=len(raw),
    authorized=True,
    unlock_execution=False,
)
res['component'] = 'irys_devnet_funding'
res['timestamp'] = datetime.now(timezone.utc).isoformat()
print(json.dumps(res, indent=2))
sys.exit(int(res.get('exit_code', 2)))
"@
    Push-Location $RepoRoot
    try {
        $Out = (& $BackendPy -c $PyCode 2>&1) -join "`n"
        $Rc = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    Write-ResultAndExit $Out $Rc
}

if ($FundingCheck) {
    $PyCode = @"
import json, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path('backend').resolve()))
from app.core.config import Settings
from app.integrations.irys_sdk_adapter import NodeIrysSdkAdapter, build_synthetic_qualification_payload

cfg = Settings()
_, raw, _ = build_synthetic_qualification_payload('proofstack-devnet-qual-v1')
f = NodeIrysSdkAdapter(cfg).assess_funding(len(raw))
st = 'PASS' if f.sufficient else ('FAIL' if f.funding_status == 'FUNDING_CHECK_FAILED' else 'BLOCKED')
out = {
    'component': 'irys_funding',
    'status': st,
    'network': f.network,
    'token': f.token,
    'bundler_url': f.bundler_url,
    'payload_bytes': f.payload_bytes,
    'price_atomic': f.price_atomic,
    'balance_atomic': f.balance_atomic,
    'sufficient': f.sufficient,
    'funding_required_atomic': f.funding_required_atomic,
    'funding_status': f.funding_status,
    'irys_balance_status': 'IRYS_BALANCE_SUFFICIENT' if f.sufficient else 'IRYS_BALANCE_INSUFFICIENT',
    'wallet_configured': f.wallet_configured,
    'detail': f.detail,
    'transaction_submitted': False,
    'upload_performed': False,
    'timestamp': datetime.now(timezone.utc).isoformat(),
}
print(json.dumps(out, indent=2))
sys.exit(0 if st == 'PASS' else (1 if st == 'FAIL' else 2))
"@
    Push-Location $RepoRoot
    try {
        $Out = (& $BackendPy -c $PyCode 2>&1) -join "`n"
        $Rc = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    Write-ResultAndExit $Out $Rc
}

if ($RecoverState) {
    $PyCode = @"
import json, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path('backend').resolve()))
from app.core.config import Settings
from app.integrations.irys_sdk_adapter import NodeIrysSdkAdapter
from app.integrations.irys_qualification_state import recover_qualification_state

adapter = NodeIrysSdkAdapter(Settings())
res = recover_qualification_state(adapter)
out = {
    'component': 'irys_qualification_recovery',
    'status': 'PASS' if res.get('recovered') else 'BLOCKED',
    'stage': 'READ_ONLY_VERIFY',
    'recovery': res,
    'transaction_submitted': False,
    'timestamp': datetime.now(timezone.utc).isoformat(),
}
print(json.dumps(out, indent=2))
sys.exit(0 if res.get('recovered') else 2)
"@
    Push-Location $RepoRoot
    try {
        $Out = (& $BackendPy -c $PyCode 2>&1) -join "`n"
        $Rc = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    Write-ResultAndExit $Out $Rc
}

if ($InspectState) {
    $PyCode = @"
import json, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path('backend').resolve()))
from app.integrations.irys_qualification_state import inspect_qualification_state

st = inspect_qualification_state()
out = {
    'component': 'irys_qualification_state',
    'status': 'PASS',
    'stage': 'READ_ONLY_VERIFY',
    'state': st,
    'transaction_submitted': False,
    'timestamp': datetime.now(timezone.utc).isoformat(),
}
print(json.dumps(out, indent=2))
sys.exit(0)
"@
    Push-Location $RepoRoot
    try {
        $Out = (& $BackendPy -c $PyCode 2>&1) -join "`n"
        $Rc = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    Write-ResultAndExit $Out $Rc
}

if ($PrepareOnly) {
    $PyCode = @"
import json, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path('backend').resolve()))
from app.core.config import Settings
from app.integrations.irys_sdk_adapter import NodeIrysSdkAdapter, build_synthetic_qualification_payload
from app.integrations.irys_qualification_state import DEFAULT_QUALIFICATION_ID, stable_qualification_idempotency_key

cfg = Settings()
adapter = NodeIrysSdkAdapter(cfg)
r = adapter.readiness()
obj, raw, sha = build_synthetic_qualification_payload(DEFAULT_QUALIFICATION_ID)
idem = stable_qualification_idempotency_key(DEFAULT_QUALIFICATION_ID, sha, cfg.irys_network)
out = {
    'component': 'irys_prepare_only',
    'status': 'PASS',
    'stage': 'PREPARE_ONLY',
    'qualification_id': DEFAULT_QUALIFICATION_ID,
    'qualification_label': obj['qualification_label'],
    'payload_bytes': len(raw),
    'sha256': sha,
    'idempotency_key': idem,
    'network': cfg.irys_network,
    'irys_status': r.status,
    'wallet_status': r.wallet_status,
    'transaction_submitted': False,
    'timestamp': datetime.now(timezone.utc).isoformat(),
}
print(json.dumps(out, indent=2))
sys.exit(0)
"@
    Push-Location $RepoRoot
    try {
        $Out = (& $BackendPy -c $PyCode 2>&1) -join "`n"
        $Rc = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    Write-ResultAndExit $Out $Rc
}

# -AuthorizeDevnetUpload: single synthetic Devnet upload + gateway SHA-256 verification
$UploadPy = @"
import json, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path('backend').resolve()))
from app.core.config import Settings
from app.integrations.irys_sdk_adapter import NodeIrysSdkAdapter, IrysUploadError, build_synthetic_qualification_payload
from app.integrations.irys_qualification_state import (
    DEFAULT_QUALIFICATION_ID,
    QualificationStateConflictError,
    begin_qualification_attempt,
    record_qualification_outcome,
)

cfg = Settings()
adapter = NodeIrysSdkAdapter(cfg)
r = adapter.readiness()
if r.status != 'READY':
    out = {
        'component': 'irys_live',
        'status': 'BLOCKED',
        'irys_status': r.status,
        'wallet_status': r.wallet_status,
        'reason': f'BLOCKED -- {r.detail}',
        'transaction_submitted': False,
        'timestamp': datetime.now(timezone.utc).isoformat(),
    }
    print(json.dumps(out, indent=2))
    sys.exit(2)

if cfg.irys_network != 'devnet' or cfg.irys_allow_mainnet or cfg.irys_use_mock:
    out = {
        'component': 'irys_live',
        'status': 'BLOCKED',
        'reason': 'BLOCKED -- Live qualification only permits devnet with mainnet and mock disabled.',
        'transaction_submitted': False,
    }
    print(json.dumps(out, indent=2))
    sys.exit(2)

rpc_ok, rpc_st, rpc_detail = adapter.probe_rpc_status()
if not rpc_ok:
    out = {'component': 'irys_live', 'status': rpc_st, 'reason': rpc_detail, 'transaction_submitted': False, 'timestamp': datetime.now(timezone.utc).isoformat()}
    print(json.dumps(out, indent=2))
    sys.exit(2 if rpc_st == 'BLOCKED' else 1)

obj, payload, expected_sha = build_synthetic_qualification_payload(DEFAULT_QUALIFICATION_ID)
funding = adapter.assess_funding(len(payload))
if not funding.sufficient:
    out = {
        'component': 'irys_live',
        'status': 'BLOCKED',
        'funding_status': funding.funding_status,
        'price_atomic': funding.price_atomic,
        'balance_atomic': funding.balance_atomic,
        'funding_required_atomic': funding.funding_required_atomic,
        'reason': f'BLOCKED -- {funding.detail}',
        'transaction_submitted': False,
        'timestamp': datetime.now(timezone.utc).isoformat(),
    }
    print(json.dumps(out, indent=2))
    sys.exit(2)

try:
    pending = begin_qualification_attempt(
        qualification_id=DEFAULT_QUALIFICATION_ID,
        payload_sha256=expected_sha,
        payload_bytes=len(payload),
        network=cfg.irys_network,
    )
except QualificationStateConflictError as exc:
    out = {
        'component': 'irys_live',
        'status': exc.state,
        'reason': str(exc),
        'transaction_submitted': False,
        'timestamp': datetime.now(timezone.utc).isoformat(),
    }
    print(json.dumps(out, indent=2))
    sys.exit(exc.exit_code)

tags = [
    {'name': 'App-Name', 'value': 'ProofStack-AI'},
    {'name': 'Artifact-Type', 'value': 'synthetic_qualification'},
    {'name': 'Qualification-Label', 'value': obj['qualification_label']},
]

try:
    receipt = adapter.upload(payload, tags, idempotency_key=pending['idempotency_key'])
    record_qualification_outcome(
        status='UPLOADED',
        transaction_id=receipt.transaction_id,
        gateway_url=receipt.gateway_url,
    )
    ver = adapter.verify_gateway(receipt.transaction_id, expected_sha)
    ok = ver.verified and ver.status == 'VERIFIED' and ver.content_size == len(payload)
    if ok:
        record_qualification_outcome(
            status='VERIFIED',
            retrieved_sha256=ver.retrieved_hash,
            retrieved_bytes=ver.content_size,
        )
    else:
        record_qualification_outcome(
            status='UPLOADED',
            retrieved_sha256=ver.retrieved_hash,
            retrieved_bytes=ver.content_size,
            error=ver.detail,
        )
    out = {
        'component': 'irys_live',
        'status': 'PASS' if ok else 'FAIL',
        'qualification_state': 'VERIFIED' if ok else 'UPLOADED',
        'network': receipt.network,
        'transaction_id': receipt.transaction_id,
        'gateway_url': receipt.gateway_url,
        'expected_sha256': expected_sha,
        'retrieved_sha256': ver.retrieved_hash,
        'expected_bytes': len(payload),
        'content_size': ver.content_size,
        'readback_status': ver.status,
        'transaction_submitted': True,
        'timestamp': datetime.now(timezone.utc).isoformat(),
    }
    print(json.dumps(out, indent=2))
    sys.exit(0 if ok else 1)
except IrysUploadError as exc:
    is_unknown = exc.code == 'upload_outcome_unknown'
    record_qualification_outcome(
        status='UPLOAD_OUTCOME_UNKNOWN' if is_unknown else 'FAILED',
        error=str(exc),
    )
    out = {
        'component': 'irys_live',
        'status': 'UNKNOWN_OUTCOME' if is_unknown else 'FAIL',
        'qualification_state': 'UPLOAD_OUTCOME_UNKNOWN' if is_unknown else 'FAILED',
        'error_code': exc.code,
        'error': str(exc),
        'transaction_submitted': is_unknown,
        'timestamp': datetime.now(timezone.utc).isoformat(),
    }
    print(json.dumps(out, indent=2))
    sys.exit(3 if is_unknown else 1)
"@

Push-Location $RepoRoot
try {
    $Out = (& $BackendPy -c $UploadPy 2>&1) -join "`n"
    $Rc = $LASTEXITCODE
} finally {
    Pop-Location
}
Write-ResultAndExit $Out $Rc
