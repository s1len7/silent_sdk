# Setup Devin CLI (official installer, docs.devin.ai). Run as admin.
# Installs the devin command to %LOCALAPPDATA%\devin\cli\bin and adds the folder
# to the user PATH. No account is configured here; sign in on first use with
# 'devin auth login' (check with 'devin auth status').
# Docs: https://docs.devin.ai/cli
# Telemetry: OpenTelemetry export is opt-in (it needs an endpoint in the otel
# block of %APPDATA%\devin\config.json) and is turned off here for good with
# otel.enabled = false plus prompt and tool content logging off, so a later
# endpoint entry cannot start exporting prompts. Environment variables alone
# cannot activate export. No other telemetry opt-out is documented.
# Training: on the free tier, customer data may be used for model training
# and the Allow training opt-out is a paid-plan setting, so it cannot be
# turned off here. Do not use Devin on private code with a free account.
# Attribution is turned off so commits and PRs get no Devin co-author line.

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
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-devin-cli' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-agent-rules.ps1')
. (Join-Path $PSScriptRoot 'lib-telemetry.ps1')

# The installer's target folder (per-user), in this session too
$devinBin = Join-Path $env:LOCALAPPDATA 'devin\cli\bin'
if (($env:Path -split ';') -notcontains $devinBin) { $env:Path = "$devinBin;$env:Path" }
$devinHome = Join-Path $env:APPDATA 'devin'

function Get-DevinPath {
    $command = Get-Command devin -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $candidate = Join-Path $devinBin 'devin.exe'
    if (Test-Path $candidate) { return $candidate }
    return $null
}

function Add-DevinBinToUserPath {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (($userPath -split ';') -notcontains $devinBin) {
        if ($userPath -and -not $userPath.EndsWith(';')) { $userPath = "$userPath;" }
        [Environment]::SetEnvironmentVariable('Path', "$userPath$devinBin", 'User')
        Test-FreshCommandPath 'devin'
        Write-LogConsole 'setup-devin-cli' "Added $devinBin to the user PATH"
        Write-Host 'Already running programs keep the old PATH until they restart'
    }
}

function Test-DevinVersion([string]$devinPath) {
    $version = ((& $devinPath --version) -join ' ').Trim()
    if ($LASTEXITCODE -ne 0) { throw "devin --version failed: exit code $LASTEXITCODE" }
    if (-not $version) { throw 'devin --version returned no version. Reinstall Devin CLI' }
    return $version
}

# Create the config folder now; the shared rules are applied by lib-agent-rules.ps1 below
New-Item -ItemType Directory -Force $devinHome | Out-Null
$telemetryChanged = Set-JsonConfigValue (Join-Path $devinHome 'config.json') @{
    'otel.enabled' = $false
    'otel.disable_user_prompt_logging' = $true
    'otel.disable_tool_logging' = $true
    'attribution' = $false
}

$devinPath = Get-DevinPath
$userPathHasBin = (([Environment]::GetEnvironmentVariable('Path', 'User') -split ';') -contains $devinBin)

# Already installed and the user PATH has the folder
if ($devinPath -and $userPathHasBin) {
    $version = Test-DevinVersion $devinPath
    Write-LogConsole 'setup-devin-cli' "Devin CLI is already installed, skipped: $version ($devinPath)"
    $rulesChanged = Invoke-AgentRules 'Devin CLI'
    if (-not $telemetryChanged -and -not $rulesChanged) { $global:SetupStepSkipped = $true }
    Test-FreshCommandPath 'devin'
    return
}

# Binary exists but the user PATH entry was missing: fix only that part
if ($devinPath -and -not $userPathHasBin) {
    Add-DevinBinToUserPath
    $version = Test-DevinVersion $devinPath
    Write-LogConsole 'setup-devin-cli' "Devin CLI setup done: $version ($devinPath)"
    Write-Host "Sign in with 'devin auth login' on first use, then run 'devin' in a new terminal"
    [void](Invoke-AgentRules 'Devin CLI')
    return
}

Write-LogConsole 'setup-devin-cli' 'Installing Devin CLI (official installer)'
$installer = Join-Path $env:TEMP 'devin-cli-install.ps1'
Invoke-WebRequest 'https://static.devin.ai/cli/setup.ps1' -OutFile $installer -UseBasicParsing -TimeoutSec 60
# The official installer ends by running the interactive 'devin setup' login
# wizard, which hangs an unattended setup and mixes install with sign-in.
# Remove that one line; sign-in stays a separate first-use step. If the line
# is gone, the installer changed shape, so stop instead of guessing.
$installerText = [IO.File]::ReadAllText($installer)
$setupLine = '& $EntryExe setup'
if (-not $installerText.Contains($setupLine)) {
    throw 'Devin installer changed: the devin setup line was not found. Check the installer before running it'
}
[IO.File]::WriteAllText($installer, $installerText.Replace($setupLine, '# devin setup skipped by silent_sdk: sign in separately with devin auth login'),
    (New-Object Text.UTF8Encoding($false)))
$installLog = Join-Path $logDir 'devin-cli-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $installer 2>&1 |
        Tee-Object -FilePath $installLog
    $installExit = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $previous
}
if ($installExit -ne 0) { throw "Devin CLI installer failed: exit code $installExit (log: $installLog)" }

$devinPath = Get-DevinPath
if (-not $devinPath) { throw "devin not found after install (expected in $devinBin)" }

# The installer adds the folder to the user PATH itself; add it here when that step was skipped or failed
Add-DevinBinToUserPath
$version = Test-DevinVersion $devinPath

Write-LogConsole 'setup-devin-cli' "Devin CLI setup done: $version ($devinPath)"
Write-Host "Sign in with 'devin auth login' on first use, then run 'devin' in a new terminal in a project folder"
Write-Host 'Free tier: limited quota, and training cannot be turned off. Do not use it on private code'
Write-Host 'Update: re-run this step'
[void](Invoke-AgentRules 'Devin CLI')
