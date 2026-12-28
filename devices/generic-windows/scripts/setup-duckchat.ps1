# Install duckchat (Duck.ai chat CLI, benoitpetit/duckduckgo-chat-cli)
# from the official GitHub release. The release has no signature, only a
# SHA-256 sidecar, so the download is installed only when the hash matches.
# Per-user install, no admin rights needed. Accepting the Duck.ai terms on
# first interactive run are pre-accepted in the config; setting a dashboard
# password stays a user step.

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

$installDir = Join-Path $env:LOCALAPPDATA 'Programs\duckchat'
$duckExe = Join-Path $installDir 'duckchat.exe'

function Skip-Step($reason) {
    Write-LogConsole 'setup-duckchat' "duckchat setup skipped: $reason"
    $global:SetupStepSkipped = $true
}

function Test-UserPath {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (-not $userPath) { return $false }
    return ($userPath -split ';') -contains $installDir
}

function Sync-UserPath {
    if (Test-UserPath) { return }
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    $newPath = if ($userPath) { "$userPath;$installDir" } else { $installDir }
    [Environment]::SetEnvironmentVariable('Path', $newPath, 'User')
    Write-LogConsole 'setup-duckchat' "Added to user PATH: $installDir"
    Write-LogConsole 'setup-duckchat' 'PATH change does not reach already running programs; open a new terminal, and restart the parent program if the terminal was opened inside one.'
}


$pathVerifyLib = Join-Path $PSScriptRoot '..\..\_shared\lib-path-verify.ps1'
if (Test-Path -LiteralPath $pathVerifyLib) { . $pathVerifyLib }
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-duckchat' "PATH verification skipped: $pathVerifyLib not found" } }


function Sync-DuckchatConfig {
    # Pre-accept the Duck.ai terms in the config so the first interactive
    # run does not stop at the terms screen (user decision 2026-12-22), and
    # move the dashboard off its default port 8765, which collides with the
    # PhoneBox settings page on the same default.
    $dashboardPort = 8767
    $configDir = Join-Path $env:APPDATA 'duckduckgo-chat-cli'
    $configFile = Join-Path $configDir 'config.json'
    New-Item -ItemType Directory -Force $configDir | Out-Null
    $config = $null
    if (Test-Path -LiteralPath $configFile -PathType Leaf) {
        try { $config = Get-Content -LiteralPath $configFile -Raw | ConvertFrom-Json } catch { $config = $null }
    }
    if (-not $config) { $config = [pscustomobject]@{} }
    $changed = $false
    if ($config.PSObject.Properties['tos_accepted']) {
        if ($config.tos_accepted -ne $true) { $config.tos_accepted = $true; $changed = $true }
    } else {
        $config | Add-Member -NotePropertyName 'tos_accepted' -NotePropertyValue $true
        $changed = $true
    }
    if (-not $config.PSObject.Properties['dashboard'] -or -not $config.dashboard) {
        $config | Add-Member -NotePropertyName 'dashboard' -NotePropertyValue ([pscustomobject]@{}) -Force
        $changed = $true
    }
    if ($config.dashboard.PSObject.Properties['port']) {
        if ($config.dashboard.port -ne $dashboardPort) { $config.dashboard.port = $dashboardPort; $changed = $true }
    } else {
        $config.dashboard | Add-Member -NotePropertyName 'port' -NotePropertyValue $dashboardPort
        $changed = $true
    }
    if (-not $changed) { return }
    $json = $config | ConvertTo-Json -Depth 10
    [IO.File]::WriteAllText($configFile, $json, (New-Object Text.UTF8Encoding($false)))
    Write-LogConsole 'setup-duckchat' "Duck.ai terms pre-accepted and dashboard port set to $dashboardPort in $configFile"
}

if ((Test-Path -LiteralPath $duckExe -PathType Leaf) -and (Test-UserPath)) {
    Sync-DuckchatConfig
    Test-FreshCommandPath 'duckchat'
    Skip-Step "duckchat is already installed: $duckExe"
    return
}

if (-not (Test-Path -LiteralPath $duckExe -PathType Leaf)) {
    $arch = switch ($env:PROCESSOR_ARCHITECTURE) {
        'AMD64' { 'amd64' }
        'ARM64' { 'arm64' }
        default { throw "Unsupported architecture: $env:PROCESSOR_ARCHITECTURE" }
    }
    Write-LogConsole 'setup-duckchat' 'Reading the latest duckduckgo-chat-cli release from GitHub'
    $release = Invoke-RestMethod 'https://api.github.com/repos/benoitpetit/duckduckgo-chat-cli/releases/latest' -UseBasicParsing -TimeoutSec 30
    $assetName = "duckduckgo-chat-cli_$($release.tag_name)_windows_$arch.exe"
    $asset = $release.assets | Where-Object { $_.name -eq $assetName } | Select-Object -First 1
    $hashAsset = $release.assets | Where-Object { $_.name -eq "$assetName.sha256" } | Select-Object -First 1
    if (-not $asset) { throw "$assetName not found in release $($release.tag_name)" }
    if (-not $hashAsset) { throw "$assetName.sha256 not found in release $($release.tag_name); refusing to install without a hash" }

    $download = Join-Path $env:TEMP $assetName
    $hashFile = "$download.sha256"
    Write-LogConsole 'setup-duckchat' "Downloading $assetName ($($release.tag_name), $([math]::Round($asset.size / 1MB)) MB)"
    & curl.exe -fL --progress-bar -o $download $asset.browser_download_url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }
    & curl.exe -fsSL -o $hashFile $hashAsset.browser_download_url
    if ($LASTEXITCODE -ne 0) { throw "Hash download failed: exit code $LASTEXITCODE" }

    $expected = ((Get-Content -LiteralPath $hashFile -Raw) -split '\s+')[0].ToLowerInvariant()
    $actual = (Get-FileHash -LiteralPath $download -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $expected) {
        Remove-Item $download, $hashFile -Force -ErrorAction SilentlyContinue
        throw "SHA-256 mismatch for $assetName; not installing"
    }
    Write-LogConsole 'setup-duckchat' 'SHA-256 verified'

    New-Item -ItemType Directory -Force $installDir | Out-Null
    Move-Item -LiteralPath $download -Destination $duckExe -Force
    Remove-Item $hashFile -Force -ErrorAction SilentlyContinue
    Write-LogConsole 'setup-duckchat' "duckchat installed: $duckExe"
}

Sync-UserPath
Sync-DuckchatConfig
Test-FreshCommandPath 'duckchat'
Write-LogConsole 'setup-duckchat' 'Next step (user): set a dashboard password before using the dashboard'
