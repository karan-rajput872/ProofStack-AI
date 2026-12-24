<#
.SYNOPSIS
  Verifies backup file existence, non-empty size, and SHA-256 manifest (Workstream I).
#>
param(
    [Parameter(Mandatory=$true)][string]$BackupFile
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path $BackupFile)) {
    Write-Output "FAIL -- Backup file not found: $BackupFile"
    exit 1
}

$Size = (Get-Item $BackupFile).Length
if ($Size -le 0) {
    Write-Output "FAIL -- Backup file is empty: $BackupFile"
    exit 1
}

$ManifestPath = "$BackupFile.sha256.json"
if (Test-Path $ManifestPath) {
    $Manifest = Get-Content $ManifestPath -Raw | ConvertFrom-Json
    $ActualHash = (Get-FileHash -Path $BackupFile -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($ActualHash -ne $Manifest.sha256) {
        Write-Output "FAIL -- SHA-256 mismatch! Expected $($Manifest.sha256), got $ActualHash"
        exit 1
    }
    Write-Output "PASS -- Backup verified ($Size bytes, SHA-256: $ActualHash)"
} else {
    Write-Output "WARNING -- No .sha256.json manifest found; file exists ($Size bytes)"
}
exit 0
