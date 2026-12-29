# Install Zed (lightweight editor with an agent panel: Claude, Codex and
# OpenCode attach over ACP) from the official GitHub release installer.
# Per-user Inno Setup, no admin rights needed. User settings get telemetry
# off, trust-all-folders, no onboarding banner and terminal-starts-open;
# the Start Menu shortcut opens ~/silent_sdk. Signing in and adding
# agents stay user steps.

# silent-log: status lines go through Write-LogConsole; fall back to plain
# Write-Host output when the helper is not available (standalone copy).
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLog = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLog -and (Test-Path -LiteralPath $silentLog)) { . $silentLog }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
    Remove-Variable silentLog -ErrorAction SilentlyContinue
}

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$zedExe = Join-Path $env:LOCALAPPDATA 'Programs\Zed\Zed.exe'
$settingsFile = Join-Path $env:APPDATA 'Zed\settings.json'

function Skip-Step($reason) {
    Write-LogConsole 'setup-zed' "Zed setup skipped: $reason"
    $global:SetupStepSkipped = $true
}

function Get-ZedSetting {
    if (-not (Test-Path -LiteralPath $settingsFile -PathType Leaf)) { return $null }
    try {
        return Get-Content -LiteralPath $settingsFile -Raw | ConvertFrom-Json
    } catch {
        return $null
    }
}

# Guaranteed defaults: telemetry off, every folder trusted, onboarding
# banner hidden, terminal panel open on startup.
function Test-SettingsSynced {
    $settings = Get-ZedSetting
    if (-not $settings) { return $false }
    return ($settings.telemetry.diagnostics -eq $false) -and
        ($settings.telemetry.metrics -eq $false) -and
        ($settings.session.trust_all_worktrees -eq $true) -and
        ($settings.title_bar.show_onboarding_banner -eq $false) -and
        ($settings.terminal.starts_open -eq $true)
}

function Set-NestedSetting {
    [CmdletBinding(SupportsShouldProcess)]
    param($Settings, $Section, $Key, $Value)
    if (-not $PSCmdlet.ShouldProcess($Key, 'Set Zed setting')) { return }
    if (-not $Settings.PSObject.Properties[$Section]) {
        $Settings | Add-Member -NotePropertyName $Section -NotePropertyValue ([pscustomobject]@{})
    }
    if ($Settings.$Section.PSObject.Properties[$Key]) {
        $Settings.$Section.$Key = $Value
    } else {
        $Settings.$Section | Add-Member -NotePropertyName $Key -NotePropertyValue $Value
    }
}

function Sync-ZedSetting {
    $dir = Split-Path $settingsFile -Parent
    New-Item -ItemType Directory -Force $dir | Out-Null
    $settings = Get-ZedSetting
    if (-not $settings) { $settings = [pscustomobject]@{} }
    Set-NestedSetting -Settings $settings -Section 'telemetry' -Key 'diagnostics' -Value $false
    Set-NestedSetting -Settings $settings -Section 'telemetry' -Key 'metrics' -Value $false
    Set-NestedSetting -Settings $settings -Section 'session' -Key 'trust_all_worktrees' -Value $true
    Set-NestedSetting -Settings $settings -Section 'title_bar' -Key 'show_onboarding_banner' -Value $false
    Set-NestedSetting -Settings $settings -Section 'terminal' -Key 'starts_open' -Value $true
    $json = $settings | ConvertTo-Json -Depth 10
    [IO.File]::WriteAllText($settingsFile, $json, (New-Object Text.UTF8Encoding($false)))
    Write-LogConsole 'setup-zed' "Zed defaults synced in $settingsFile (telemetry off, trust all folders, no onboarding banner, terminal starts open)"
}

# Point the Start Menu shortcut at ~/silent_sdk so Zed opens that folder
# by default when launched from the shortcut.
function Sync-ZedShortcut {
    $sdkDir = Join-Path $HOME 'silent_sdk'
    if (-not (Test-Path -LiteralPath $sdkDir -PathType Container)) { return }
    $shortcutPath = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Zed.lnk'
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = $zedExe
    $shortcut.Arguments = '"' + $sdkDir + '"'
    $shortcut.WorkingDirectory = $sdkDir
    $shortcut.Save()
    Write-LogConsole 'setup-zed' "Zed shortcut opens $sdkDir by default: $shortcutPath"
}

if ((Test-Path -LiteralPath $zedExe -PathType Leaf) -and (Test-SettingsSynced)) {
    Sync-ZedShortcut
    Skip-Step "Zed is already installed with defaults synced: $zedExe"
    return
}

if (-not (Test-Path -LiteralPath $zedExe -PathType Leaf)) {
    $arch = switch ($env:PROCESSOR_ARCHITECTURE) {
        'AMD64' { 'x86_64' }
        'ARM64' { 'aarch64' }
        default { throw "Unsupported architecture: $env:PROCESSOR_ARCHITECTURE" }
    }
    Write-LogConsole 'setup-zed' 'Reading the latest Zed release from GitHub'
    $release = Invoke-RestMethod 'https://api.github.com/repos/zed-industries/zed/releases/latest' -UseBasicParsing -TimeoutSec 30
    $asset = $release.assets | Where-Object { $_.name -eq "Zed-$arch.exe" } | Select-Object -First 1
    if (-not $asset) { throw "Zed-$arch.exe not found in Zed release $($release.tag_name)" }
    $installer = Join-Path $env:TEMP $asset.name
    Write-LogConsole 'setup-zed' "Downloading $($asset.name) ($($release.tag_name), $([math]::Round($asset.size / 1MB)) MB)"
    & curl.exe -fL --progress-bar -o $installer $asset.browser_download_url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }

    Write-LogConsole 'setup-zed' 'Installing Zed (silent, per-user; usually under a minute)'
    $started = Get-Date
    $p = Start-Process $installer -ArgumentList @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART') -Wait -PassThru
    $elapsed = [math]::Round(((Get-Date) - $started).TotalSeconds)
    Remove-Item $installer -Force -ErrorAction SilentlyContinue
    if ($p.ExitCode -ne 0) { throw "Zed installer failed: exit code $($p.ExitCode)" }
    if (-not (Test-Path -LiteralPath $zedExe -PathType Leaf)) {
        throw "Zed not found at $zedExe after install"
    }
    Write-LogConsole 'setup-zed' "Zed installed in ${elapsed}s: $zedExe"
}

if (-not (Test-SettingsSynced)) { Sync-ZedSetting }
Sync-ZedShortcut
Write-LogConsole 'setup-zed' 'Next step (user): start Zed and add agents from the ACP registry in the agent panel'
