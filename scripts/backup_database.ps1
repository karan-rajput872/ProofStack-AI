<#
.SYNOPSIS
  Non-destructive database backup script (Workstream I).
  Supports local SQLite DBs and outputs a SHA-256 checksum manifest.
#>
param(
    [string]$SourceDb = "backend\data\proofstack_dev.db",
    [string]$BackupDir = "backend\data\backups"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$SrcPath = if ([System.IO.Path]::IsPathRooted($SourceDb)) { $SourceDb } else { Join-Path $RepoRoot $SourceDb }
$DstDir = if ([System.IO.Path]::IsPathRooted($BackupDir)) { $BackupDir } else { Join-Path $RepoRoot $BackupDir }

if (-not (Test-Path $SrcPath)) {
    Write-Output "BLOCKED -- Source SQLite database not found at $SrcPath"
    exit 2
}

if (-not (Test-Path $DstDir)) { New-Item -ItemType Directory -Path $DstDir -Force | Out-Null }

$Stamp = (Get-Date).ToString("yyyyMMdd_HHmmss")
$BackupFile = Join-Path $DstDir ("proofstack_backup_" + $Stamp + ".db")
Copy-Item -Path $SrcPath -Destination $BackupFile -Force

$Hash = (Get-FileHash -Path $BackupFile -Algorithm SHA256).Hash.ToLowerInvariant()
$Manifest = @{
    backup_file = $BackupFile
    sha256 = $Hash
    size_bytes = (Get-Item $BackupFile).Length
    created_at = (Get-Date).ToString("o")
}
$ManifestPath = "$BackupFile.sha256.json"
$Manifest | ConvertTo-Json | Set-Content -Path $ManifestPath -Encoding UTF8

Write-Output "PASS -- Backup created: $BackupFile (SHA-256: $Hash)"
exit 0
