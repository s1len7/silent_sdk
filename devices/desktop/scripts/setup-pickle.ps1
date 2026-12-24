# Setup Pickle (Pickle, Inc. official Windows app): install the .msix from
# the official site pickle.com (files are served from downloads.pickle.com).
# The download file name carries the version, so the current .msix link is
# read from the official site at install time instead of pinning a version.
# The app is not launched and no login is done here; sign in on first run.
# Requires Windows 11 24H2 or later.
# Docs: https://pickle.com
# Telemetry/data: no local opt-out switch was found, so nothing is changed
# here. Account and data settings live inside the app.

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null

function Get-PicklePackage {
    Get-AppxPackage -Name 'Pickle.Desktop' -ErrorAction SilentlyContinue |
        Select-Object -First 1
}

$package = Get-PicklePackage
if ($package) {
    Write-Host "Pickle is already installed, skipped: $($package.PackageFullName)"
    $global:SetupStepSkipped = $true
    return
}

# Find the current Windows installer link on the official site. Only links
# on downloads.pickle.com ending in .msix are accepted.
Write-Host 'Finding the Pickle Windows installer on pickle.com'
$page = Invoke-WebRequest -UseBasicParsing -Uri 'https://pickle.com' -TimeoutSec 60
$match = [regex]::Match($page.Content, 'https://downloads\.pickle\.com/[^"''\s<>]+\.msix')
if (-not $match.Success) {
    throw 'No Pickle .msix link found on https://pickle.com. Download it by hand from the app download menu there'
}
$downloadUrl = $match.Value
$msix = Join-Path $env:TEMP (Split-Path $downloadUrl -Leaf)
Write-Host "Downloading $downloadUrl"
& curl.exe -fL --progress-bar -o $msix $downloadUrl
if ($LASTEXITCODE -ne 0) { throw "Downloading Pickle failed: exit code $LASTEXITCODE" }

$installLog = Join-Path $logDir 'pickle-install.log'
Write-Host 'Installing Pickle (Add-AppxPackage)'
try {
    Add-AppxPackage -Path $msix -ErrorAction Stop
    "installer=$msix url=$downloadUrl exit_code=0" | Out-File -FilePath $installLog -Encoding utf8
} catch {
    "installer=$msix url=$downloadUrl error=$($_.Exception.Message)" | Out-File -FilePath $installLog -Encoding utf8
    throw "Pickle install failed: $($_.Exception.Message) (log: $installLog)"
}

$package = Get-PicklePackage
if (-not $package) { throw "Pickle package Pickle.Desktop not found after install (log: $installLog)" }
if ($package.Publisher -notmatch 'Pickle, Inc\.') {
    throw "Pickle publisher is not Pickle, Inc.: $($package.Publisher)"
}
Write-Host "Pickle setup done: $($package.PackageFullName)"
Write-Host 'On first run: open Pickle from the Start menu and sign in'
