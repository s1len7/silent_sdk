# Setup Junie CLI (official installer, junie.jetbrains.com).
# Installs the junie shim to %USERPROFILE%\.local\bin and the payload to
# %USERPROFILE%\.local\share\junie, and puts the bin folder on the user PATH.
# No account is configured here; sign in with a JetBrains Account (or a Junie
# API key) on first use. The free Lite tier needs that sign-in.
# Docs: https://junie.jetbrains.com/docs/junie-cli.html
# Telemetry: anonymous statistics sharing is turned off here
# (shareAnonymousStatistics = "false" in ~/.junie/settings.json and the
# JUNIE_SHARE_ANONYMOUS_STATISTICS user environment variable). Detailed data
# collection for non-commercial licenses is a separate JetBrains account/IDE
# setting (Settings > Data Sharing) with no CLI switch.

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
$pathVerifyLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-path-verify.ps1' }
if (Test-Path -LiteralPath $pathVerifyLib) { . $pathVerifyLib }
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-junie-cli' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-telemetry.ps1')

# The installer's shim folder, in this session too (a fresh install only updates PATH for new processes)
$junieBin = Join-Path $HOME '.local\bin'
if (($env:Path -split ';') -notcontains $junieBin) { $env:Path = "$junieBin;$env:Path" }

function Get-JuniePath {
    $command = Get-Command junie -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    foreach ($name in 'junie.bat', 'junie.cmd', 'junie.exe') {
        $candidate = Join-Path $junieBin $name
        if (Test-Path $candidate) { return $candidate }
    }
    return $null
}

function Add-JunieBinToUserPath {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (($userPath -split ';') -notcontains $junieBin) {
        if ($userPath -and -not $userPath.EndsWith(';')) { $userPath = "$userPath;" }
        [Environment]::SetEnvironmentVariable('Path', "$userPath$junieBin", 'User')
        Test-FreshCommandPath 'junie'
        Write-LogConsole 'setup-junie-cli' "Added $junieBin to the user PATH"
    }
}

function Test-JunieVersion([string]$juniePath) {
    $version = ((& $juniePath --version) -join ' ').Trim()
    if ($LASTEXITCODE -ne 0) { throw "junie --version failed: exit code $LASTEXITCODE" }
    if (-not $version) { throw 'junie --version returned no version. Reinstall Junie CLI' }
    return $version
}

$telemetryChanged = Set-JsonConfigValue (Join-Path $HOME '.junie\settings.json') @{ 'shareAnonymousStatistics' = 'false' }
$telemetryChanged = (Set-UserEnvValue 'JUNIE_SHARE_ANONYMOUS_STATISTICS' 'false') -or $telemetryChanged
# Default to Junie's free Lite preset (mix.lite) in ~/.junie/config.json to avoid paid-tier default usage.
$defaultsChanged = Set-JsonConfigValue (Join-Path $HOME '.junie\config.json') @{ 'model' = 'mix.lite' }

$juniePath = Get-JuniePath
$userPathHasBin = (([Environment]::GetEnvironmentVariable('Path', 'User') -split ';') -contains $junieBin)

# Already installed and the user PATH has the folder
if ($juniePath -and $userPathHasBin) {
    Write-LogConsole 'setup-junie-cli' "Junie CLI is already installed, skipped: $juniePath"
    if (-not $telemetryChanged -and -not $defaultsChanged) { $global:SetupStepSkipped = $true }
    Test-FreshCommandPath 'junie'
    return
}

# Shim exists but the user PATH entry was missing: fix only that part
if ($juniePath -and -not $userPathHasBin) {
    Add-JunieBinToUserPath
    $version = Test-JunieVersion $juniePath
    Write-LogConsole 'setup-junie-cli' "Junie CLI setup done: $version ($juniePath)"
    Write-Host "Run 'junie' in a new terminal"
    return
}

Write-LogConsole 'setup-junie-cli' 'Installing Junie CLI (official installer)'
$installer = Join-Path $env:TEMP 'junie-install.ps1'
Invoke-WebRequest 'https://junie.jetbrains.com/install.ps1' -OutFile $installer -UseBasicParsing -TimeoutSec 60
$installLog = Join-Path $logDir 'junie-cli-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $installer 2>&1 | ForEach-Object {
        Write-Host $_
        $_ | Out-File -FilePath $installLog -Append -Encoding utf8
    }
    $installExit = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $previous
}
if ($installExit -ne 0) { throw "Junie CLI installer failed: exit code $installExit (log: $installLog)" }

$juniePath = Get-JuniePath
if (-not $juniePath) { throw "junie not found after install (expected in $junieBin)" }

# The installer adds the folder to the user PATH itself; add it here when that step was skipped or failed
Add-JunieBinToUserPath
$version = Test-JunieVersion $juniePath

Write-LogConsole 'setup-junie-cli' "Junie CLI setup done: $version ($juniePath)"
Write-Host "Sign in with a JetBrains Account on first use, then run 'junie' in a new terminal in a project folder"
Write-Host 'Update: junie update'
