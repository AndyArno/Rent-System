param(
    [string]$SshHost = "your-vps-host",
    [string]$RemoteBackupDir = "/opt/backups/rent",
    [string]$LocalBackupDir = (Join-Path (Split-Path -Parent $PSScriptRoot) "data\offsite_backups"),
    [int]$KeepCount = 30
)

$ErrorActionPreference = "Stop"

New-Item -ItemType Directory -Force -Path $LocalBackupDir | Out-Null

Write-Host "Querying latest backup on ${SshHost}:${RemoteBackupDir} ..."
$latestFile = ssh $SshHost "ls -1t ${RemoteBackupDir}/rent-data-*.db 2>/dev/null | head -n 1"
$latestFile = ($latestFile | Out-String).Trim()

if (-not $latestFile) {
    Write-Error "No rent-data-*.db backup found on ${SshHost}:${RemoteBackupDir}"
    exit 1
}

$baseName = Split-Path -Leaf $latestFile
$destPath = Join-Path $LocalBackupDir $baseName

if (Test-Path $destPath) {
    Write-Host "Latest backup already exists locally: $destPath"
} else {
    Write-Host "Downloading $latestFile -> $destPath ..."
    scp "${SshHost}:${latestFile}" "$destPath"
    Write-Host "Downloaded successfully."
}

# Prune old local copies beyond KeepCount
Get-ChildItem -Path $LocalBackupDir -Filter "rent-data-*.db" |
    Sort-Object LastWriteTime -Descending |
    Select-Object -Skip $KeepCount |
    Remove-Item -Force -ErrorAction SilentlyContinue
