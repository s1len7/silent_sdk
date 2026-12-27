# Setup the GitHub CLI (gh, official winget package GitHub.cli).
# Desktop script, called right after the git step. Not a generic-windows
# module: gh login leaves a credential on the machine, which does not
# belong on a borrowed PC.
# Run as the user who will use gh: the telemetry setting is per-user.
# No login is done here: run "gh auth login" once in an interactive
# terminal. Until then gh works for public data only.
# Docs: https://cli.github.com/
# Telemetry: opt-out, on by default since gh 2.91. This sets
# "gh config set telemetry disabled" and keeps it in the skip check.
# Ads: none.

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

function Get-GhPath([switch]$PreferInstalledLocation) {
    # After a winget install/upgrade, check the standard location first: an
    # older or broken gh earlier on PATH would otherwise shadow the new one
    $candidates = @(
        "$env:ProgramFiles\GitHub CLI\gh.exe",
        "$env:LOCALAPPDATA\Programs\GitHub CLI\gh.exe"
    )
    if ($PreferInstalledLocation) {
        foreach ($candidate in $candidates) {
            if (Test-Path -LiteralPath $candidate) { return $candidate }
        }
    }
    $command = Get-Command gh -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command) { return $command.Source }
    # A session opened before the install does not have gh on PATH yet
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
    return $null
}

function Get-GhVersion([string]$GhPath) {
    if (-not $GhPath) { return $null }
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { $out = (& $GhPath --version 2>&1 | Out-String) } finally { $ErrorActionPreference = $previous }
    if ($out -match 'gh version ([0-9]+(\.[0-9]+)+)') { return $Matches[1] }
    return $null
}

function Test-GhTelemetryOff([string]$GhPath) {
    if (-not $GhPath) { return $false }
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { $out = (& $GhPath config get telemetry 2>$null | Out-String).Trim() } finally { $ErrorActionPreference = $previous }
    return ($out -eq 'disabled')
}

function Test-GhOnPath([string]$GhPath) {
    if (-not $GhPath) { return $false }
    $dir = (Split-Path $GhPath).TrimEnd('\')
    foreach ($scope in 'Machine', 'User') {
        # Installers write entries like "C:\Program Files\GitHub CLI\"
        $entries = [Environment]::GetEnvironmentVariable('Path', $scope) -split ';' |
            ForEach-Object { [Environment]::ExpandEnvironmentVariables($_).TrimEnd('\') }
        if ($entries -contains $dir) { return $true }
    }
    return $false
}

function Add-GhToUserPath([string]$GhPath) {
    $dir = Split-Path $GhPath
    # Read the registry value unexpanded so existing %VAR% entries stay as
    # they are; GetEnvironmentVariable returns them already expanded
    $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true)
    try {
        $raw = [string]$key.GetValue('Path', '', [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
        $entries = @($raw -split ';' | Where-Object { $_ })
        $expanded = $entries | ForEach-Object { [Environment]::ExpandEnvironmentVariables($_).TrimEnd('\') }
        if ($expanded -notcontains $dir.TrimEnd('\')) {
            $key.SetValue('Path', (($entries + $dir) -join ';'), [Microsoft.Win32.RegistryValueKind]::ExpandString)
            Write-LogConsole 'setup-github-cli' "Added to user PATH: $dir (applies to new terminals)"
        }
    } finally { $key.Close() }
}

function Invoke-WingetGh([string[]]$WingetArgs) {
    $winget = (Get-Command winget -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    if (-not $winget) { throw 'winget not found. Install App Installer from the Microsoft Store first' }
    $installLog = Join-Path $logDir 'winget-GitHub.cli.log'
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $winget @WingetArgs --id GitHub.cli -e --silent --accept-package-agreements `
            --accept-source-agreements --disable-interactivity 2>&1 |
            Tee-Object -FilePath $installLog
    } finally { $ErrorActionPreference = $previous }
    # The installer adds gh to PATH, but this session still has the old one;
    # merge instead of replacing so paths the parent setup added survive
    $merged = @($env:Path -split ';') +
        @([Environment]::GetEnvironmentVariable('Path', 'Machine') -split ';') +
        @([Environment]::GetEnvironmentVariable('Path', 'User') -split ';')
    $env:Path = (@($merged | Where-Object { $_ } | Select-Object -Unique) -join ';')
}

$gh = Get-GhPath
$version = Get-GhVersion $gh
if ($version -and (Test-GhTelemetryOff $gh) -and (Test-GhOnPath $gh)) {
    Write-LogConsole 'setup-github-cli' "GitHub CLI $version is already set up, skipped"
    $global:SetupStepSkipped = $true
    return
}

if (-not $version) {
    Write-LogConsole 'setup-github-cli' 'Installing GitHub CLI (winget GitHub.cli)'
    # An exe that exists but does not run needs --force; a plain install
    # would stop at "already installed" and leave the broken copy
    if ($gh) { Invoke-WingetGh @('install', '--force') } else { Invoke-WingetGh @('install') }
    $gh = Get-GhPath -PreferInstalledLocation
    $version = Get-GhVersion $gh
    if (-not $version) { throw 'gh --version did not report a version after install' }
}

if (-not (Test-GhOnPath $gh)) { Add-GhToUserPath $gh }

if (-not (Test-GhTelemetryOff $gh)) {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { & $gh config set telemetry disabled 2>&1 | Out-Null } finally { $ErrorActionPreference = $previous }
    if (-not (Test-GhTelemetryOff $gh)) {
        # gh before 2.91 does not know the telemetry key; upgrade once and retry
        Write-LogConsole 'setup-github-cli' 'Telemetry setting failed, upgrading GitHub CLI and retrying'
        Invoke-WingetGh @('upgrade')
        $gh = Get-GhPath -PreferInstalledLocation
        $version = Get-GhVersion $gh
        $previous = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try { & $gh config set telemetry disabled 2>&1 | Out-Null } finally { $ErrorActionPreference = $previous }
        if (-not (Test-GhTelemetryOff $gh)) {
            # The old gh was not winget-managed (upgrade was a no-op); install
            # the winget copy and set telemetry on that one
            Invoke-WingetGh @('install')
            $gh = Get-GhPath -PreferInstalledLocation
            $version = Get-GhVersion $gh
            $previous = $ErrorActionPreference
            $ErrorActionPreference = 'Continue'
            try { & $gh config set telemetry disabled 2>&1 | Out-Null } finally { $ErrorActionPreference = $previous }
        }
    }
    if (-not (Test-GhTelemetryOff $gh)) { throw 'gh telemetry could not be turned off' }
    Write-LogConsole 'setup-github-cli' 'Telemetry off: gh config telemetry=disabled'
}

Write-LogConsole 'setup-github-cli' "GitHub CLI $version setup done"
Write-Host 'Update: winget upgrade --id GitHub.cli -e'
Write-Host "First run: open a new terminal and run 'gh auth login' once"
