# Setup scrcpy (Genymobile.scrcpy) and Android platform-tools
# (Google.PlatformTools, for adb) via winget. Windows common script:
# desktop calls it from its full setup. scrcpy mirrors and controls an
# Android phone from a PC window over USB or wireless debugging; adb is
# what pairs and discovers the phone (tools/silent-tray/scrcpy/
# connect-scrcpy.ps1 does the connecting). scrcpy bundles its own adb.exe, but
# platform-tools puts a standalone adb on PATH for pairing, mDNS
# discovery, and every other Android tool.
# Docs: https://github.com/Genymobile/scrcpy
# Telemetry: none. scrcpy and platform-tools have no telemetry,
# analytics, ads, or account; they only talk to the phone you connect
# (checked 2026-12-31).
# Ads: none.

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
$global:SetupStepSkipped = $false
New-Item -ItemType Directory -Force $logDir | Out-Null

# winget installs these per-user under WinGet\Packages; a session opened
# before the install does not have them on PATH yet, so look there too
function Get-ToolPath([string]$Name, [string]$PackageGlob, [string]$RelativeExe) {
    # The winget package location first: scrcpy bundles its own adb.exe
    # and its folder lands on PATH, so a PATH-first lookup would mistake
    # that bundled adb for platform-tools and skip installing it. A
    # broken exe earlier on PATH would also shadow a fresh install.
    $found = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\$PackageGlob\$RelativeExe" `
        -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($found) { return $found.FullName }
    $command = Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command -and $command.Source -notlike '*\Genymobile.scrcpy_*\*') { return $command.Source }
    return $null
}

function Get-ToolVersion([string]$Path, [string]$Pattern) {
    if (-not $Path) { return $null }
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { $out = (& $Path --version 2>&1 | Out-String) } finally { $ErrorActionPreference = $previous }
    if ($out -match $Pattern) { return $Matches[1] }
    return $null
}

function Invoke-WingetInstall([string]$Id, [switch]$Force) {
    $winget = (Get-Command winget -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    if (-not $winget) { throw 'winget not found. Install App Installer from the Microsoft Store first' }
    $installLog = Join-Path $logDir "winget-$Id.log"
    $wingetArgs = @('install', '--id', $Id, '-e', '--silent', '--accept-package-agreements',
        '--accept-source-agreements', '--disable-interactivity')
    if ($Force) { $wingetArgs += '--force' }
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $winget @wingetArgs 2>&1 | Tee-Object -FilePath $installLog
    } finally { $ErrorActionPreference = $previous }
    if ($LASTEXITCODE -ne 0) { throw "winget install $Id failed: exit code $LASTEXITCODE (log: $installLog)" }
    # The installer updates PATH, but this session still has the old one;
    # merge instead of replacing so paths the parent setup added survive
    $merged = @($env:Path -split ';') +
        @([Environment]::GetEnvironmentVariable('Path', 'Machine') -split ';') +
        @([Environment]::GetEnvironmentVariable('Path', 'User') -split ';')
    $env:Path = (@($merged | Where-Object { $_ } | Select-Object -Unique) -join ';')
}

$tools = @(
    @{ Name = 'scrcpy'; Id = 'Genymobile.scrcpy'; Glob = 'Genymobile.scrcpy_*'; Exe = 'scrcpy-win64-*\scrcpy.exe'; Pattern = 'scrcpy ([0-9]+(\.[0-9]+)+)' }
    @{ Name = 'adb'; Id = 'Google.PlatformTools'; Glob = 'Google.PlatformTools_*'; Exe = 'platform-tools\adb.exe'; Pattern = 'Android Debug Bridge version ([0-9]+(\.[0-9]+)+)' }
)

$missing = @()
foreach ($tool in $tools) {
    $tool.Path = Get-ToolPath -Name $tool.Name -PackageGlob $tool.Glob -RelativeExe $tool.Exe
    $tool.Version = Get-ToolVersion $tool.Path $tool.Pattern
    if (-not $tool.Version) { $missing += $tool }
}

if ($missing.Count -eq 0) {
    Write-LogConsole 'setup-scrcpy' "scrcpy $($tools[0].Version) and adb $($tools[1].Version) are already installed, skipped"
    $global:SetupStepSkipped = $true
    return
}

foreach ($tool in $missing) {
    Write-LogConsole 'setup-scrcpy' "Installing $($tool.Name) (winget $($tool.Id))"
    # An exe that exists but does not run needs --force; a plain install
    # would stop at "already installed" and leave the broken copy
    Invoke-WingetInstall $tool.Id -Force:([bool]$tool.Path)
    $tool.Path = Get-ToolPath -Name $tool.Name -PackageGlob $tool.Glob -RelativeExe $tool.Exe
    $tool.Version = Get-ToolVersion $tool.Path $tool.Pattern
    if (-not $tool.Version) { throw "$($tool.Name) --version did not report a version after install" }
}

Write-LogConsole 'setup-scrcpy' "scrcpy $($tools[0].Version) and adb $($tools[1].Version) setup done"
Write-Host 'Update: winget upgrade --id Genymobile.scrcpy -e; winget upgrade --id Google.PlatformTools -e'
Write-Host 'Connect a phone: tools\silent-tray\scrcpy\connect-scrcpy.ps1 (wireless debugging must be on)'
