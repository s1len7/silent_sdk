# Setup Grok Build CLI (official installer, x.ai). Run as admin.
# Grok Build is the renamed Cursor (SpaceX acquired Cursor in Aug 2026 and
# renamed it on 2026-11-30): this module installs only the terminal agent
# (the grok command in %USERPROFILE%\.grok\bin, added to the user PATH by
# the installer), not the desktop app (the former Cursor editor, whose
# setup-cursor steps stay disabled).
# No account is configured here; sign in on first use by running 'grok'
# (browser sign-in). Check the setup with 'grok inspect'.
# Docs: https://docs.grok.com/build/overview
# Telemetry: turned off in %USERPROFILE%\.grok\config.toml (features
# telemetry and feedback, telemetry trace_upload and mixpanel_enabled).
# Training/retention: coding-data retention is off by default since
# 2026-07-12 and '/privacy opt-out' in the TUI disables coding-data
# sharing; the account-level "Improve the model" setting (grok.com
# Settings, Data) must also be off and can only be checked after sign-in.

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
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-grok-build-cli' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-agent-rules.ps1')
. (Join-Path $PSScriptRoot 'lib-telemetry.ps1')

# The installer's target folder (per-user), in this session too
$grokHome = Join-Path $env:USERPROFILE '.grok'
$grokBin = Join-Path $grokHome 'bin'
if (($env:Path -split ';') -notcontains $grokBin) { $env:Path = "$grokBin;$env:Path" }

function Get-GrokPath {
    $command = Get-Command grok -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $candidate = Join-Path $grokBin 'grok.exe'
    if (Test-Path $candidate) { return $candidate }
    return $null
}

function Add-GrokBinToUserPath {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (($userPath -split ';') -notcontains $grokBin) {
        if ($userPath -and -not $userPath.EndsWith(';')) { $userPath = "$userPath;" }
        [Environment]::SetEnvironmentVariable('Path', "$userPath$grokBin", 'User')
        Test-FreshCommandPath 'grok'
        Write-LogConsole 'setup-grok-build-cli' "Added $grokBin to the user PATH"
        Write-Host 'Already running programs keep the old PATH until they restart'
    }
    # The installer writes the PATH to the registry itself; from an SSH
    # session its change notice never reaches Explorer, so send it again
    # in the interactive session (see Send-UserEnvChange in lib-telemetry.ps1)
    try { [void](Send-UserEnvChange) }
    catch { Write-Warning "Environment change notice failed: $($_.Exception.Message). Open a new terminal or sign in again to use grok" }
}

function Test-GrokVersion([string]$grokPath) {
    $version = ((& $grokPath --version) -join ' ').Trim()
    if ($LASTEXITCODE -ne 0) { throw "grok --version failed: exit code $LASTEXITCODE" }
    if (-not $version) { throw 'grok --version returned no version. Reinstall Grok Build CLI' }
    return $version
}

function Disable-GrokTelemetry {
    $config = Join-Path $grokHome 'config.toml'
    $changed = $false
    if (Set-TomlConfigValue $config 'features' 'telemetry' 'false') { $changed = $true }
    if (Set-TomlConfigValue $config 'features' 'feedback' 'false') { $changed = $true }
    if (Set-TomlConfigValue $config 'telemetry' 'trace_upload' 'false') { $changed = $true }
    if (Set-TomlConfigValue $config 'telemetry' 'mixpanel_enabled' 'false') { $changed = $true }
    return $changed
}

$grokPath = Get-GrokPath
$userPathHasBin = (([Environment]::GetEnvironmentVariable('Path', 'User') -split ';') -contains $grokBin)

# Already installed and the user PATH has the folder
if ($grokPath -and $userPathHasBin) {
    $version = Test-GrokVersion $grokPath
    Write-LogConsole 'setup-grok-build-cli' "Grok Build CLI is already installed, skipped: $version ($grokPath)"
    $telemetryChanged = Disable-GrokTelemetry
    $rulesChanged = Invoke-AgentRules 'Grok Build CLI'
    if (-not $telemetryChanged -and -not $rulesChanged) { $global:SetupStepSkipped = $true }
    Test-FreshCommandPath 'grok'
    return
}

# Binary exists but the user PATH entry was missing: fix only that part
if ($grokPath -and -not $userPathHasBin) {
    Add-GrokBinToUserPath
    $version = Test-GrokVersion $grokPath
    [void](Disable-GrokTelemetry)
    Write-LogConsole 'setup-grok-build-cli' "Grok Build CLI setup done: $version ($grokPath)"
    Write-Host "Sign in by running 'grok' in a new terminal in a project folder"
    [void](Invoke-AgentRules 'Grok Build CLI')
    return
}

Write-LogConsole 'setup-grok-build-cli' 'Installing Grok Build CLI (official installer)'
$installer = Join-Path $env:TEMP 'grok-build-cli-install.ps1'
Invoke-WebRequest 'https://x.ai/cli/unified/install.ps1' -OutFile $installer -UseBasicParsing -TimeoutSec 60
$installLog = Join-Path $logDir 'grok-build-cli-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $installer 2>&1 |
        Tee-Object -FilePath $installLog
    $installExit = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $previous
}
if ($installExit -ne 0) { throw "Grok Build CLI installer failed: exit code $installExit (log: $installLog)" }

$grokPath = Get-GrokPath
if (-not $grokPath) { throw "grok not found after install (expected in $grokBin)" }

# The installer adds the folder to the user PATH itself; add it here when that step was skipped or failed
Add-GrokBinToUserPath
$version = Test-GrokVersion $grokPath
[void](Disable-GrokTelemetry)

Write-LogConsole 'setup-grok-build-cli' "Grok Build CLI setup done: $version ($grokPath)"
Write-Host "Sign in by running 'grok' in a new terminal in a project folder, then run '/privacy' and keep coding-data sharing off"
Write-Host 'Also turn off "Improve the model" in grok.com Settings, Data after sign-in'
Write-Host 'Free tier: limited quota, amount not published'
Write-Host 'Update: re-run this step'
[void](Invoke-AgentRules 'Grok Build CLI')
