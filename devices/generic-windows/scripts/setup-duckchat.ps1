# Install duckchat (Duck.ai chat CLI, benoitpetit/duckduckgo-chat-cli)
# from the official GitHub release. The release has no signature, only a
# SHA-256 sidecar, so the download is installed only when the hash matches.
# Per-user install, no admin rights needed. Accepting the Duck.ai terms on
# first interactive run and setting a dashboard password stay user steps.
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$installDir = Join-Path $env:LOCALAPPDATA 'Programs\duckchat'
$duckExe = Join-Path $installDir 'duckchat.exe'

function Skip-Step($reason) {
    Write-Host "duckchat setup skipped: $reason"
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
    Write-Host "Added to user PATH: $installDir"
    Write-Host 'PATH change does not reach already running programs; open a new terminal, and restart the parent program if the terminal was opened inside one.'
}


function Test-FreshCommandPath([string]$Command) {
    # Verify the command resolves with the registry Machine+User PATH, the
    # PATH a newly opened terminal gets. The current process PATH is not
    # proof: an SSH install does not reach the interactive session.
    $freshPath = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
        [Environment]::GetEnvironmentVariable('Path', 'User')
    $savedPath = $env:Path
    try {
        $env:Path = $freshPath
        $found = Get-Command $Command -ErrorAction SilentlyContinue
    } finally {
        $env:Path = $savedPath
    }
    if (-not $found) {
        throw "$Command does not resolve with the registry PATH; PATH registration is broken"
    }
    Write-Host "Verified with fresh-terminal PATH: $($found.Source)"
}

if ((Test-Path -LiteralPath $duckExe -PathType Leaf) -and (Test-UserPath)) {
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
    Write-Host 'Reading the latest duckduckgo-chat-cli release from GitHub'
    $release = Invoke-RestMethod 'https://api.github.com/repos/benoitpetit/duckduckgo-chat-cli/releases/latest' -UseBasicParsing -TimeoutSec 30
    $assetName = "duckduckgo-chat-cli_$($release.tag_name)_windows_$arch.exe"
    $asset = $release.assets | Where-Object { $_.name -eq $assetName } | Select-Object -First 1
    $hashAsset = $release.assets | Where-Object { $_.name -eq "$assetName.sha256" } | Select-Object -First 1
    if (-not $asset) { throw "$assetName not found in release $($release.tag_name)" }
    if (-not $hashAsset) { throw "$assetName.sha256 not found in release $($release.tag_name); refusing to install without a hash" }

    $download = Join-Path $env:TEMP $assetName
    $hashFile = "$download.sha256"
    Write-Host "Downloading $assetName ($($release.tag_name), $([math]::Round($asset.size / 1MB)) MB)"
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
    Write-Host 'SHA-256 verified'

    New-Item -ItemType Directory -Force $installDir | Out-Null
    Move-Item -LiteralPath $download -Destination $duckExe -Force
    Remove-Item $hashFile -Force -ErrorAction SilentlyContinue
    Write-Host "duckchat installed: $duckExe"
}

Sync-UserPath
Test-FreshCommandPath 'duckchat'
Write-Host 'Next steps (user): run duckchat once and accept the Duck.ai terms; set a dashboard password before using the dashboard'
