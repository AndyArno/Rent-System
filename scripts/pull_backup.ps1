param(
    [string]$SshHost = "your-vps-host",
    [string]$RemoteBackupDir = "/opt/backups/rent",
    [string]$LocalBackupDir = (Join-Path (Split-Path -Parent $PSScriptRoot) "data\offsite_backups"),
    [int]$RecentDays = 20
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

# Tiered retention: keep all backups within RecentDays, plus the latest valid backup of each calendar month permanently
$cutoff = (Get-Date).AddDays(-$RecentDays)
$pattern = '^rent-data-(\d{8})-(\d{6})\.db$'
$candidates = @()

foreach ($file in (Get-ChildItem -Path $LocalBackupDir -File -Filter "rent-data-*.db")) {
    if ($file.Length -le 0) { continue }
    if ($file.Name -notmatch $pattern) { continue }
    $datePart = $Matches[1]
    $timePart = $Matches[2]
    try {
        $dt = [datetime]::ParseExact("${datePart}-${timePart}", "yyyyMMdd-HHmmss", [System.Globalization.CultureInfo]::InvariantCulture)
    } catch {
        continue
    }
    $candidates += [PSCustomObject]@{
        File = $file
        YM   = $datePart.Substring(0, 6)
        DT   = $dt
    }
}

$monthlyLatest = @{}
foreach ($item in $candidates) {
    $ym = $item.YM
    if (-not $monthlyLatest.ContainsKey($ym) -or ($item.DT -gt $monthlyLatest[$ym].DT) -or ($item.DT -eq $monthlyLatest[$ym].DT -and $item.File.Name -gt $monthlyLatest[$ym].File.Name)) {
        $monthlyLatest[$ym] = $item
    }
}

$pruned = 0
foreach ($item in $candidates) {
    if ($item.File.FullName -eq $destPath -or $item.DT -ge $cutoff -or $item.File.FullName -eq $monthlyLatest[$item.YM].File.FullName) {
        continue
    }
    Remove-Item -Path $item.File.FullName -Force -ErrorAction SilentlyContinue
    $pruned++
}

if ($pruned -gt 0) {
    Write-Host "Pruned $pruned expired local backup(s)."
}
