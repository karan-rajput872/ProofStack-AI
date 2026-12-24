<#
.SYNOPSIS
  Docker / Podman build and runtime qualification script (Workstream F2).
  Returns exit code: 0 = PASS, 1 = FAIL, 2 = BLOCKED.
#>
param(
    [string]$JsonOut = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$Runtime = $null

if (Get-Command docker -ErrorAction SilentlyContinue) {
    $Runtime = "docker"
} elseif (Get-Command podman -ErrorAction SilentlyContinue) {
    $Runtime = "podman"
}

if (-not $Runtime) {
    $msg = "BLOCKED -- CONTAINER RUNTIME NOT INSTALLED (docker and podman not found)"
    Write-Output $msg
    if ($JsonOut) {
        $dir = Split-Path -Parent $JsonOut
        if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
        @{ component = "docker"; status = "BLOCKED"; reason = $msg; timestamp = (Get-Date).ToString("o") } | ConvertTo-Json | Set-Content -Path $JsonOut -Encoding UTF8
    }
    exit 2
}

$ImageTag = "proofstack-ai-backend:qual"
$ContainerName = "proofstack-qual-" + ([guid]::NewGuid().ToString("N").Substring(0, 8))
$Status = "FAIL"

try {
    & $Runtime build -t $ImageTag "$RepoRoot\backend"
    if ($LASTEXITCODE -ne 0) { throw "Image build failed" }

    & $Runtime run -d --name $ContainerName -p 18000:8000 -e APP_ENV=development -e EXECUTION_MODE=demo $ImageTag | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Container start failed" }

    $healthy = $false
    for ($i = 0; $i -lt 15; $i++) {
        Start-Sleep -Seconds 1
        try {
            $resp = Invoke-WebRequest -Uri "http://127.0.0.1:18000/health" -UseBasicParsing -TimeoutSec 2
            if ($resp.StatusCode -eq 200) { $healthy = $true; break }
        } catch {}
    }

    if ($healthy) {
        $Status = "PASS"
        Write-Output "PASS — Docker image built and /health responded 200 OK"
    } else {
        Write-Output "FAIL — Container did not become healthy on /health"
    }
} finally {
    & $Runtime rm -f $ContainerName 2>$null | Out-Null
}

if ($JsonOut) {
    $dir = Split-Path -Parent $JsonOut
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    @{ component = "docker"; status = $Status; runtime = $Runtime; timestamp = (Get-Date).ToString("o") } | ConvertTo-Json | Set-Content -Path $JsonOut -Encoding UTF8
}

if ($Status -eq "PASS") { exit 0 } else { exit 1 }
