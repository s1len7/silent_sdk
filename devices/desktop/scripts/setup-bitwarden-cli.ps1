# Setup the Bitwarden CLI (official native executable, no Node.js needed) and connect it
# to the Vaultwarden server in devices/desktop/.env (VAULTWARDEN_URL). Run as admin.
# The native Windows x64 zip from bitwarden.com is unpacked to ~/.local/bin\bw.exe,
# the same folder the standalone uv installer and uv tool commands use.
# Same process as devices/imac-27-2019/scripts/setup_bitwarden_cli.sh:
# install the CLI, read VAULTWARDEN_URL, require HTTPS, and set it with `bw config server`.
# The master password and session key are never read or stored here.
# Docs: https://bitwarden.com/help/cli/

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
$pathVerifyLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-path-verify.ps1' }
if (Test-Path -LiteralPath $pathVerifyLib) { . $pathVerifyLib }
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-bitwarden-cli' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
$deviceDir = Split-Path $PSScriptRoot
$envFile = Join-Path $deviceDir '.env'
$envExample = Join-Path $deviceDir '.env.example'
. (Join-Path $repoRoot 'tools\shared\lib-env-file.ps1')
$placeholder = 'https://vaultwarden.<synology-ddns>.synology.me'

$binDir = "$env:USERPROFILE\.local\bin"
$bwPath = Join-Path $binDir 'bw.exe'
if (($env:Path -split ';') -notcontains $binDir) { $env:Path = "$binDir;$env:Path" }

# Run bw and return stdout/exit code. Native stderr (e.g. the unreachable-server warning
# from `bw config server`) is ignored: Windows PowerShell 5.1 turns it into an error when
# $ErrorActionPreference is Stop, and bw still saves the server setting and exits 0.
function Invoke-Bw {
    param([Parameter(Mandatory)][string[]]$Arguments)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $output = & $bwPath @Arguments 2>$null
        return [pscustomobject]@{
            ExitCode = $LASTEXITCODE
            Output   = (@($output) -join "`n").Trim()
        }
    } finally {
        $ErrorActionPreference = $previous
    }
}

# The last non-empty line: bw can print a first-run data file notice before the value
function Get-LastLine([string]$Text) {
    $lines = @($Text -split "`n" | Where-Object { $_.Trim() })
    if ($lines.Count) { return $lines[-1].Trim() }
    return ''
}

# 1. Install the native executable when missing. An npm-installed bw.cmd does
# not count: this step guarantees the native bw.exe, so a machine set up with
# the old npm module still gets the native one here.
$installedNow = $false
if (-not (Test-Path $bwPath)) {
    $arch = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
    if ($arch -ne 'AMD64') {
        throw "The official native Bitwarden CLI is Windows x64 only, found $arch. On arm64 the official docs say to install with npm instead"
    }
    Write-LogConsole 'setup-bitwarden-cli' 'Installing the Bitwarden CLI (official native executable, ~/.local/bin)'
    $installLog = Join-Path $logDir 'bitwarden-cli-install.log'
    $zip = Join-Path $env:TEMP 'bitwarden-cli.zip'
    $extractDir = Join-Path $env:TEMP 'bitwarden-cli-extract'
    $downloadUrl = 'https://bitwarden.com/download/?app=cli&platform=windows'
    "Downloading $downloadUrl" | Out-File -FilePath $installLog -Encoding utf8
    & curl.exe -fL --progress-bar -o $zip $downloadUrl
    if ($LASTEXITCODE -ne 0) { throw "Downloading the Bitwarden CLI failed: exit code $LASTEXITCODE (log: $installLog)" }
    try {
        if (Test-Path $extractDir) { Remove-Item $extractDir -Recurse -Force }
        Expand-ArchiveWithHeartbeat -LiteralPath $zip -DestinationPath $extractDir -Force
        $extracted = Get-ChildItem $extractDir -Recurse -Filter 'bw.exe' | Select-Object -First 1
        if (-not $extracted) { throw "bw.exe not found in the downloaded zip (log: $installLog)" }
        New-Item -ItemType Directory -Force $binDir | Out-Null
        Copy-Item $extracted.FullName $bwPath -Force
        "Installed $bwPath" | Out-File -FilePath $installLog -Append -Encoding utf8
    } finally {
        Remove-Item $zip, $extractDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    if (-not (Test-Path $bwPath)) { throw "bw.exe not found after install: $bwPath" }
    $installedNow = $true
}

# The user PATH must contain ~/.local/bin, or a new terminal cannot find bw
$pathChanged = $false
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if (($userPath -split ';') -notcontains $binDir) {
    [Environment]::SetEnvironmentVariable('Path', "$binDir;$userPath", 'User')
    Test-FreshCommandPath 'bw'
    Write-LogConsole 'setup-bitwarden-cli' "Added $binDir to the user PATH (applies to new terminals; already running programs keep the old PATH until they restart)"
    $pathChanged = $true
    $userPath = "$binDir;$userPath"
}

# An old npm install can shadow the native bw.exe when the npm folder comes
# first in the user PATH. Warn instead of deleting it: removing the npm
# package is the user's call.
$npmShim = "$env:APPDATA\npm\bw.cmd"
if (Test-Path $npmShim) {
    $pathDirs = @($userPath -split ';')
    if ($pathDirs.IndexOf("$env:APPDATA\npm") -lt $pathDirs.IndexOf($binDir)) {
        Write-Warning "The npm Bitwarden CLI ($npmShim) comes before $binDir in the user PATH and shadows the native bw.exe in new terminals. Remove it with: npm uninstall -g @bitwarden/cli"
    }
}

$versionResult = Invoke-Bw -Arguments '--version'
if ($versionResult.ExitCode -ne 0) { throw "bw --version failed: exit code $($versionResult.ExitCode)" }
$version = Get-LastLine $versionResult.Output
if (-not $version) { throw 'bw --version returned no version. Delete bw.exe and rerun this step' }

# 2. Read VAULTWARDEN_URL from .env (create it from the example on first run)
if (Initialize-EnvFile -EnvFile $envFile -EnvExample $envExample) {
    Write-LogConsole 'setup-bitwarden-cli' "Created $envFile. Replace the example VAULTWARDEN_URL, then run this step again."
    $global:SetupStepSkipped = $true
    Test-FreshCommandPath 'bw'
    return
}
$values = @{}
foreach ($line in Get-Content $envFile) {
    if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$') {
        $values[$Matches[1]] = $Matches[2].Trim('"', "'")
    }
}
$serverUrl = $values['VAULTWARDEN_URL']
if (-not $serverUrl) {
    Write-LogConsole 'setup-bitwarden-cli' "VAULTWARDEN_URL is empty in $envFile. Add the Vaultwarden URL and run this step again."
    $global:SetupStepSkipped = $true
    Test-FreshCommandPath 'bw'
    return
}
if ($serverUrl -eq $placeholder) {
    Write-LogConsole 'setup-bitwarden-cli' "Replace the example VAULTWARDEN_URL in $envFile, then run this step again."
    $global:SetupStepSkipped = $true
    Test-FreshCommandPath 'bw'
    return
}
if ($serverUrl -notmatch '^https://') { throw 'VAULTWARDEN_URL must use HTTPS' }
$serverUrl = $serverUrl.TrimEnd('/')

# 3. Connect the CLI to Vaultwarden (skip when it is already connected and
# nothing was installed or repaired above)
$current = Invoke-Bw -Arguments 'config', 'server'
if ($current.ExitCode -ne 0) { throw "bw config server failed: exit code $($current.ExitCode)" }
if ((Get-LastLine $current.Output) -eq $serverUrl) {
    if (-not $installedNow -and -not $pathChanged) {
        Write-LogConsole 'setup-bitwarden-cli' "Bitwarden CLI $version is connected to Vaultwarden, skipped"
        $global:SetupStepSkipped = $true
    } else {
        Write-LogConsole 'setup-bitwarden-cli' "Bitwarden CLI $version is connected to Vaultwarden"
    }
    return
}
Write-LogConsole 'setup-bitwarden-cli' 'Configuring the Bitwarden CLI server'
$set = Invoke-Bw -Arguments 'config', 'server', $serverUrl
if ($set.ExitCode -ne 0) { throw "bw config server failed: exit code $($set.ExitCode)" }
$current = Invoke-Bw -Arguments 'config', 'server'
if ($current.ExitCode -ne 0) { throw "bw config server failed: exit code $($current.ExitCode)" }
if ((Get-LastLine $current.Output) -ne $serverUrl) {
    throw 'Bitwarden CLI server configuration did not match VAULTWARDEN_URL'
}
Write-LogConsole 'setup-bitwarden-cli' "Bitwarden CLI $version is connected to Vaultwarden"
