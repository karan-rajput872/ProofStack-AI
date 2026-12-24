<#
.SYNOPSIS
  Controlled database restore script (Workstream I).
  Requires explicit -ConfirmRestore switch and verifies SHA-256 before restoring.
#>
param(
    [Parameter(Mandatory=$true)][string]$BackupFile,
    [Parameter(Mandatory=$true)][string]$TargetDb,
    [switch]$ConfirmRestore
)

$ErrorActionPreference = "Stop"
if (-not $ConfirmRestore) {
    Write-Output "BLOCKED -- Restoration requires explicit -ConfirmRestore flag. No files modified."
    exit 2
}

& "$PSScriptRoot\verify_backup.ps1" -BackupFile $BackupFile
if ($LASTEXITCODE -ne 0) { exit 1 }

if (Test-Path $TargetDb) {
    $Answer = Read-Host "Target database '$TargetDb' already exists. Type RESTORE to overwrite"
    if ($Answer -ne "RESTORE") {
        Write-Output "ABORTED -- User did not confirm overwrite."
        exit 2
    }
}

$Parent = Split-Path -Parent $TargetDb
if ($Parent -and -not (Test-Path $Parent)) { New-Item -ItemType Directory -Path $Parent -Force | Out-Null }
Copy-Item -Path $BackupFile -Destination $TargetDb -Force
Write-Output "PASS -- Restored $BackupFile to $TargetDb"
exit 0
