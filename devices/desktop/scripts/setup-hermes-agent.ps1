# Setup Hermes Agent on desktop: the shared install lives in
# devices/generic-windows/scripts/setup-hermes-agent.ps1 (official installer,
# user PATH, access grant, telemetry off in config.yaml, agent rules sync).
# Desktop adds only what is specific to this machine, where Hermes is already
# connected: free-model sync, the Discord connector check and a --version
# verification. -SkipTrialGuide because the free trial guidance is for fresh
# devices; desktop already ran 'hermes setup'.
# Docs: https://hermesagent.com
# Telemetry: handled by the generic module (shared metrics off in config.yaml).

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

# Default model must be a Nous Portal free model; the paid default
# (anthropic/claude-opus-4.6) fails with no credits on a free account
function Test-HermesFreeModel {
    $hermesHome = if ($env:HERMES_HOME) { $env:HERMES_HOME } else { Join-Path $env:LOCALAPPDATA 'hermes' }
    $configPath = Join-Path $hermesHome 'config.yaml'
    if (-not (Test-Path $configPath)) { return $false }
    foreach ($line in [IO.File]::ReadAllLines($configPath)) {
        if ($line -match '^\s+default:\s*".*:free"\s*$') { return $true }
    }
    return $false
}

function Sync-HermesFreeModel([string]$hermesPath) {
    if (Test-HermesFreeModel) { return $false }
    foreach ($candidate in 'stepfun/step-3.7-flash:free', 'tencent/hy4-flash:free', 'upstage/solar-mini4:free') {
        & $hermesPath config set model.default $candidate | Out-Null
        if ($LASTEXITCODE -eq 0) { break }
    }
    if ($LASTEXITCODE -ne 0) { throw "hermes config set model.default failed: exit code $LASTEXITCODE" }
    Write-LogConsole 'setup-hermes-agent' "Free model set: model.default = $candidate"
    return $true
}

function Test-HermesVersion([string]$hermesPath) {
    $version = ((& $hermesPath --version) -join ' ').Trim()
    if ($LASTEXITCODE -ne 0) { throw "hermes --version failed: exit code $LASTEXITCODE" }
    if (-not $version) { throw 'hermes --version returned no version. Reinstall Hermes Agent' }
    return $version
}

# Read-only Discord connector check. The connect flow itself is browser-based, so this
# only reports the state and prints the command to run when the connector is missing.
function Write-DiscordConnectorStatus([string]$hermesPath) {
    if (-not $hermesPath) {
        Write-LogConsole 'setup-hermes-agent' 'Discord connector check skipped: hermes not found'
        return
    }
    $line = (& $hermesPath connectors list 2>&1) | Where-Object { $_ -match '^discordbot\s+(\S+)' } | Select-Object -First 1
    if (-not $line) {
        Write-LogConsole 'setup-hermes-agent' 'Discord connector check: discordbot not found in `hermes connectors list`'
        Write-Host 'Connect the Discord connector in your browser, then run: hermes connectors connect discordbot'
        return
    }
    if ($line -match '^discordbot\s+connected\s*$') {
        Write-LogConsole 'setup-hermes-agent' 'Discord connector check: connected'
        return
    }
    Write-LogConsole 'setup-hermes-agent' 'Discord connector check: discordbot is not connected'
    Write-Host 'Connect the Discord connector in your browser, then run: hermes connectors connect discordbot'
}

# Shared base: install or repair, PATH, access, telemetry, rules. It sets
# $global:SetupStepSkipped only when nothing at all changed.
$global:SetupStepSkipped = $false
& (Join-Path $repoRoot 'devices\generic-windows\scripts\setup-hermes-agent.ps1') -SkipTrialGuide
$hermesPath = $global:HermesAgentPath
if (-not $hermesPath) { throw 'hermes not found after the generic setup step' }

$modelChanged = Sync-HermesFreeModel $hermesPath
if ($modelChanged) { $global:SetupStepSkipped = $false }

if ($global:HermesAgentFreshInstall) {
    $version = Test-HermesVersion $hermesPath
    Write-LogConsole 'setup-hermes-agent' "Hermes Agent version: $version ($hermesPath)"
    Write-Host "Run 'hermes setup' once to connect a model, then 'hermes' in a new terminal in a project folder"
} elseif ($global:HermesAgentPathOrAccessRepaired) {
    $version = Test-HermesVersion $hermesPath
    Write-LogConsole 'setup-hermes-agent' "Hermes Agent version: $version ($hermesPath)"
    Write-Host "Run 'hermes' in a new terminal"
}

Write-DiscordConnectorStatus $hermesPath
