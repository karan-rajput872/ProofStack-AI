<#
.SYNOPSIS
  Stage B (Future Qualification): Supabase S3-Compatible Storage Qualification Wrapper.
  Prompts securely for S3 credentials, defaults bucket to 'proofstack-documents',
  runs scripts/qualify_object_storage.py (connect, head_bucket, synthetic upload/readback/SHA-256/delete),
  and restores all S3_* environment variables in a finally block.
#>
param(
    [string]$BucketName = "proofstack-documents",
    [string]$JsonOut = "docs\external_qualification\s3-qualification.json"
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$PythonExe = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
$Runner = Join-Path $RepoRoot "scripts\qualify_object_storage.py"

if (-not (Test-Path $PythonExe) -or -not (Test-Path $Runner)) {
    Write-Output "BLOCKED: Python virtualenv or qualify_object_storage.py not found."
    exit 2
}

function ConvertFrom-SecureStringPlain {
    param([Parameter(Mandatory = $true)][System.Security.SecureString]$SecureValue)
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecureValue)
    try {
        return [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
    }
    finally {
        [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    }
}

$envNames = @("S3_BUCKET_NAME", "S3_ENDPOINT_URL", "S3_REGION", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY")
$saved = @{}
foreach ($name in $envNames) {
    $path = "Env:$name"
    if (Test-Path $path) {
        $saved[$name] = (Get-Item $path).Value
    }
    else {
        $saved[$name] = $null
    }
}

$runnerExit = 2
$plainKeyId = $null
$plainSecret = $null

try {
    $endpoint = Read-Host "Enter Supabase S3 Endpoint URL (https://<project-ref>.storage.supabase.co/storage/v1/s3)"
    $region = Read-Host "Enter Supabase S3 Region (e.g. ap-south-1, us-east-1)"
    $secKeyId = Read-Host "Enter S3 Access Key ID (input hidden)" -AsSecureString
    $secSecret = Read-Host "Enter S3 Secret Access Key (input hidden)" -AsSecureString

    $plainKeyId = (ConvertFrom-SecureStringPlain -SecureValue $secKeyId).Trim()
    $plainSecret = (ConvertFrom-SecureStringPlain -SecureValue $secSecret).Trim()

    if (-not ($BucketName -and $BucketName.Trim()) -or -not ($endpoint -and $endpoint.Trim()) -or -not $plainKeyId -or -not $plainSecret) {
        Write-Output "BLOCKED: S3_BUCKET_NAME, S3_ENDPOINT_URL, S3_ACCESS_KEY_ID, and S3_SECRET_ACCESS_KEY are required."
        $runnerExit = 2
    }
    else {
        $env:S3_BUCKET_NAME = $BucketName.Trim()
        $env:S3_ENDPOINT_URL = $endpoint.Trim()
        $env:S3_REGION = if ($region -and $region.Trim()) { $region.Trim() } else { "auto" }
        $env:S3_ACCESS_KEY_ID = $plainKeyId
        $env:S3_SECRET_ACCESS_KEY = $plainSecret

        $outPath = if ([System.IO.Path]::IsPathRooted($JsonOut)) { $JsonOut } else { Join-Path $RepoRoot $JsonOut }
        & $PythonExe $Runner --json-out $outPath
        $runnerExit = $LASTEXITCODE
    }
}
finally {
    $plainKeyId = $null
    $plainSecret = $null
    foreach ($name in $envNames) {
        if ($null -ne $saved[$name]) {
            Set-Item "Env:$name" -Value $saved[$name]
        }
        else {
            Remove-Item "Env:$name" -ErrorAction SilentlyContinue
        }
    }
}

exit $runnerExit
