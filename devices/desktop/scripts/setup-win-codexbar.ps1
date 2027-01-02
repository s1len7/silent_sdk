# Install Win-CodexBar from official GitHub releases and connect its Nous quota sources.
# Run as admin. Install the app -> set Hermes home -> update existing PhoneBox quota widgets.

$repoRoot = if ($PSScriptRoot) { (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path } else { $null }

# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($repoRoot) { Join-Path $repoRoot 'tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
$heartbeatLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-heartbeat.ps1' }
if (Test-Path -LiteralPath $heartbeatLib) { . $heartbeatLib }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
$installDir = Join-Path $env:LOCALAPPDATA 'Programs\CodexBar'
$codexBarExe = Join-Path $installDir 'CodexBar.exe'
$codexBarCli = Join-Path $installDir 'codexbar-cli.exe'
$hermesHome = Join-Path $env:LOCALAPPDATA 'hermes'
$phoneBoxConfig = Join-Path $env:APPDATA 'PhoneBox\config.json'

function Get-PhoneBoxQuotaState {
    param([string]$Path)

    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        return [pscustomobject]@{ Exists = $false; Configured = $true; Config = $null; Widgets = @() }
    }

    try {
        $config = [IO.File]::ReadAllText($Path) | ConvertFrom-Json -ErrorAction Stop
    } catch {
        throw "PhoneBox config is invalid JSON and was not changed: $Path"
    }

    # PhoneBox uses the widget providers list when present, otherwise the global CodexBar tracked list
    $globalProviders = @()
    if ($config.codexBar -and $config.codexBar.providers -is [array]) { $globalProviders = @($config.codexBar.providers) }

    $widgets = @()
    if ($config.pages -is [array]) {
        for ($pageIndex = 0; $pageIndex -lt $config.pages.Count; $pageIndex++) {
            $page = $config.pages[$pageIndex]
            if ($page.widgets -isnot [array]) { continue }
            for ($widgetIndex = 0; $widgetIndex -lt $page.widgets.Count; $widgetIndex++) {
                $widget = $page.widgets[$widgetIndex]
                if ($widget.type -ne 'quotas') { continue }
                $providers = if ($widget.options -and $widget.options.providers -is [array]) { @($widget.options.providers) } else { $globalProviders }
                $widgets += [pscustomobject]@{
                    PageIndex = $pageIndex
                    WidgetIndex = $widgetIndex
                    WidgetId = [string]$widget.id
                    Providers = @($providers)
                }
            }
        }
    }

    $configured = $true
    foreach ($widget in $widgets) {
        if ($widget.Providers -notcontains 'nous') { $configured = $false }
    }

    return [pscustomobject]@{ Exists = $true; Configured = $configured; Config = $config; Widgets = @($widgets) }
}

function Add-NousToPhoneBoxQuotaProvider {
    param([string]$Path)

    $state = Get-PhoneBoxQuotaState $Path
    if (-not $state.Exists -or $state.Configured) { return $false }

    $changes = @()
    foreach ($widget in $state.Widgets) {
        if ($widget.Providers -contains 'nous') { continue }

        $changes += [pscustomobject]@{
            pageIndex = $widget.PageIndex
            widgetIndex = $widget.WidgetIndex
            widgetId = $widget.WidgetId
            providers = @($widget.Providers)
        }
        $widgetConfig = $state.Config.pages[$widget.PageIndex].widgets[$widget.WidgetIndex]
        if (-not $widgetConfig.PSObject.Properties['options'] -or -not $widgetConfig.options) {
            $widgetConfig | Add-Member -NotePropertyName options -NotePropertyValue ([pscustomobject]@{}) -Force
        }
        $widgetConfig.options | Add-Member -NotePropertyName providers -NotePropertyValue (@($widget.Providers) + 'nous') -Force
    }
    if ($changes.Count -eq 0) { return $false }

    # Back up only the provider lists being changed; PhoneBox config can contain tokens.
    $timestamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $backupPath = "$Path.ai-quotas-backup-$timestamp.json"
    $suffix = 1
    while (Test-Path -LiteralPath $backupPath) {
        $backupPath = "$Path.ai-quotas-backup-$timestamp-$suffix.json"
        $suffix++
    }
    $backup = [pscustomobject]@{
        createdAt = (Get-Date -Format o)
        configPath = $Path
        widgets = @($changes)
    }
    [IO.File]::WriteAllText($backupPath, ($backup | ConvertTo-Json -Depth 20), (New-Object Text.UTF8Encoding($false)))
    [IO.File]::WriteAllText($Path, ($state.Config | ConvertTo-Json -Depth 100), (New-Object Text.UTF8Encoding($false)))
    Write-LogConsole 'setup-win-codexbar' "PhoneBox AI quotas providers updated. Provider-list backup: $backupPath"
    return $true
}

# PhoneBox reads the providers enabled in Win-CodexBar, so nous must be enabled there too
function Test-CodexBarNousEnabled {
    if (-not (Test-Path -LiteralPath $codexBarCli -PathType Leaf)) { return $false }
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $output = (& $codexBarCli config providers --json 2>$null) -join ''
        $exitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previous
    }
    if ($exitCode -ne 0 -or -not $output) { throw "codexbar-cli config providers failed: exit code $exitCode" }
    $providers = $output | ConvertFrom-Json
    [bool](@($providers) | Where-Object { $_.provider -eq 'nous' -and $_.enabled })
}

$phoneBoxState = Get-PhoneBoxQuotaState $phoneBoxConfig
$installed = Test-Path -LiteralPath $codexBarExe -PathType Leaf
$nousEnabled = if ($installed) { Test-CodexBarNousEnabled } else { $false }
$userHermesHome = [Environment]::GetEnvironmentVariable('HERMES_HOME', 'User')
$hermesConfigured = $userHermesHome -eq $hermesHome

if ($installed -and $nousEnabled -and $hermesConfigured -and $phoneBoxState.Configured) {
    Write-LogConsole 'setup-win-codexbar' "Win-CodexBar and Nous PhoneBox setup are already configured, skipped: $codexBarExe"
    $global:SetupStepSkipped = $true
    return
}

if (-not $installed) {
    New-Item -ItemType Directory -Force $logDir | Out-Null
    Write-LogConsole 'setup-win-codexbar' 'Checking the latest Win-CodexBar release on GitHub'
    $release = Invoke-RestMethod 'https://api.github.com/repos/nesszer/Win-CodexBar/releases/latest' -UseBasicParsing -TimeoutSec 30
    $asset = $release.assets | Where-Object name -match '^CodexBar-[\d.]+-Setup\.exe$' | Select-Object -First 1
    if (-not $asset) { throw 'Win-CodexBar setup installer was not found in the latest GitHub release' }
    if ($asset.browser_download_url -notmatch '^https://github\.com/nesszer/Win-CodexBar/releases/download/') {
        throw 'Win-CodexBar installer URL is not from the official GitHub releases repository'
    }

    $expectedHash = $null
    if ($asset.digest -match '^sha256:([a-fA-F0-9]{64})$') {
        $expectedHash = $Matches[1]
    } else {
        $checksumAsset = $release.assets | Where-Object name -eq "$($asset.name).sha256" | Select-Object -First 1
        if (-not $checksumAsset) { throw 'Win-CodexBar installer SHA-256 was not published with the release' }
        $checksumPath = Join-Path $env:TEMP $checksumAsset.name
        Invoke-WebRequest $checksumAsset.browser_download_url -OutFile $checksumPath -UseBasicParsing -TimeoutSec 30
        $checksumText = [IO.File]::ReadAllText($checksumPath)
        $checksumMatch = [regex]::Match($checksumText, '^\s*([a-fA-F0-9]{64})(?:\s+\*?\S+)?\s*$')
        if (-not $checksumMatch.Success) { throw 'Win-CodexBar release SHA-256 file has an unsupported format' }
        $expectedHash = $checksumMatch.Groups[1].Value
    }

    $installer = Join-Path $env:TEMP $asset.name
    Write-LogConsole 'setup-win-codexbar' "Downloading Win-CodexBar $($release.tag_name) from the official release"
    Write-LogConsole 'setup-win-codexbar' "Downloading $(Split-Path $installer -Leaf)"
    & curl.exe -fL --progress-bar -o $installer $asset.browser_download_url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }
    $actualHash = (Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash
    if ($actualHash -ne $expectedHash) { throw 'Win-CodexBar installer SHA-256 did not match the official release digest' }

    $installLog = Join-Path $logDir 'win-codexbar-install.log'
    $arguments = "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /DIR=`"$installDir`" /LOG=`"$installLog`""
    $process = Wait-ProcessWithHeartbeat -FilePath $installer -ArgumentList $arguments -Label 'installing Win-CodexBar'
    if ($process.ExitCode -notin 0, 3010) { throw "Win-CodexBar installer failed: exit code $($process.ExitCode) (log: $installLog)" }
    if (-not (Test-Path -LiteralPath $codexBarExe -PathType Leaf)) { throw "Win-CodexBar was not found after install: $codexBarExe (log: $installLog)" }
    Write-LogConsole 'setup-win-codexbar' "Win-CodexBar $($release.tag_name) installed: $codexBarExe"
}

if ($installed -and -not $nousEnabled) {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $enableOutput = & $codexBarCli config enable nous 2>&1
        $enableExit = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previous
    }
    if ($enableExit -ne 0) { throw "Enabling the nous provider in Win-CodexBar failed: exit code $enableExit ($($enableOutput -join ' '))" }
    Write-LogConsole 'setup-win-codexbar' 'Enabled the nous provider in Win-CodexBar'
}

if (-not $hermesConfigured) {
    [Environment]::SetEnvironmentVariable('HERMES_HOME', $hermesHome, 'User')
    Write-LogConsole 'setup-win-codexbar' "Set user environment variable HERMES_HOME to $hermesHome (new terminals only)"
}

if (-not $phoneBoxState.Configured) {
    [void](Add-NousToPhoneBoxQuotaProvider $phoneBoxConfig)
}

Write-LogConsole 'setup-win-codexbar' 'Win-CodexBar and Nous PhoneBox setup done'
