# Setup Muse (Meta official Windows app): install "Muse from Meta" from the
# Microsoft Store through winget (store id 9PPFK9B2FP5M). The store listing
# published by Meta is the official Windows distribution; do not install a
# Muse .exe/.msi from other websites. The app is not launched and no login
# is done here; sign in with the Meta account on first run.
# Docs: https://apps.microsoft.com/detail/9ppfk9b2fp5m
# Telemetry/data: no local opt-out switch was found. Model-training use is
# an account setting (Muse Settings > Data controls > Help improve our AI
# models), so it is not changed here.

# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null

function Get-MusePackage {
    Get-AppxPackage -Name 'Facebook.Muse' -ErrorAction SilentlyContinue |
        Select-Object -First 1
}

$package = Get-MusePackage
if ($package) {
    Write-LogConsole 'setup-muse' "Muse is already installed, skipped: $($package.PackageFullName)"
    $global:SetupStepSkipped = $true
    return
}

$winget = (Get-Command winget.exe -ErrorAction SilentlyContinue).Source
if (-not $winget) {
    throw 'winget not found. Run the winget step first'
}

Write-LogConsole 'setup-muse' 'Installing Muse from Meta (Microsoft Store 9PPFK9B2FP5M)'
$installLog = Join-Path $logDir 'muse-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & $winget install --id 9PPFK9B2FP5M --source msstore --exact --accept-package-agreements --accept-source-agreements 2>&1 |
        Tee-Object -FilePath $installLog
} finally {
    $ErrorActionPreference = $previous
}
if ($LASTEXITCODE -ne 0) { throw "winget install Muse failed: exit code $LASTEXITCODE (log: $installLog)" }

$package = Get-MusePackage
if (-not $package) { throw "Muse package Facebook.Muse not found after install (log: $installLog)" }
Write-LogConsole 'setup-muse' "Muse setup done: $($package.PackageFullName)"
Write-Host 'On first run: open Muse from the Start menu and sign in'
