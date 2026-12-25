# Install Zed (lightweight editor with an agent panel: Claude, Codex and
# OpenCode attach over ACP) from the official GitHub release installer.
# Per-user Inno Setup, no admin rights needed. Telemetry is turned off in
# the user settings; signing in and adding agents stay user steps.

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

function Test-TelemetryOff {
    if (-not (Test-Path -LiteralPath $settingsFile -PathType Leaf)) { return $false }
    try {
        $settings = Get-Content -LiteralPath $settingsFile -Raw | ConvertFrom-Json
    } catch {
        return $false
    }
    return ($settings.telemetry.diagnostics -eq $false) -and
        ($settings.telemetry.metrics -eq $false)
}

function Sync-TelemetryOff {
    $dir = Split-Path $settingsFile -Parent
    New-Item -ItemType Directory -Force $dir | Out-Null
    $settings = $null
    if (Test-Path -LiteralPath $settingsFile -PathType Leaf) {
        try { $settings = Get-Content -LiteralPath $settingsFile -Raw | ConvertFrom-Json } catch { $settings = $null }
    }
    if (-not $settings) { $settings = [pscustomobject]@{} }
    $telemetry = [pscustomobject]@{ diagnostics = $false; metrics = $false }
    if ($settings.PSObject.Properties['telemetry']) {
        $settings.telemetry = $telemetry
    } else {
        $settings | Add-Member -NotePropertyName 'telemetry' -NotePropertyValue $telemetry
    }
    $json = $settings | ConvertTo-Json -Depth 10
    [IO.File]::WriteAllText($settingsFile, $json, (New-Object Text.UTF8Encoding($false)))
    Write-LogConsole 'setup-zed' "Zed telemetry turned off in $settingsFile"
}

if ((Test-Path -LiteralPath $zedExe -PathType Leaf) -and (Test-TelemetryOff)) {
    Skip-Step "Zed is already installed with telemetry off: $zedExe"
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

if (-not (Test-TelemetryOff)) { Sync-TelemetryOff }
Write-LogConsole 'setup-zed' 'Next step (user): start Zed and add agents from the ACP registry in the agent panel'
