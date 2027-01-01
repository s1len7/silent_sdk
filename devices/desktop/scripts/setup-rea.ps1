# Setup REA (Reverse Engineer Anything, npm rea-agents): install the rea command, then
# register its MCP server and bundled workflow skill with every detected agent.
# Run as admin, after the agents and Node.js are installed. Hopper (deep native
# analysis) is not installed here; JS/Electron and .NET analysis work without it.
# Docs: https://github.com/morluto/rea

# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
. (Join-Path $PSScriptRoot 'lib-agent-detect.ps1')
. (Join-Path $PSScriptRoot 'lib-addon.ps1')
$script:didWork = $false

# Node.js and the npm global bin in this session too (a fresh install only updates PATH for new processes)
foreach ($dir in "$env:ProgramFiles\nodejs", "$env:LOCALAPPDATA\Programs\nodejs", "$env:APPDATA\npm") {
    if ((Test-Path $dir) -and (($env:Path -split ';') -notcontains $dir)) { $env:Path = "$dir;$env:Path" }
}

# Prefer the .cmd shim: PowerShell may pick rea.ps1 first, which the default execution
# policy can block in a new terminal
function Get-ReaPath {
    foreach ($name in 'rea.cmd', 'rea.exe', 'rea') {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    return $null
}

$reaPath = Get-ReaPath
if (-not $reaPath) {
    $npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
    if (-not $npm) {
        throw 'npm not found. Run setup-nodejs.ps1 first to install Node.js'
    }
    $script:didWork = $true
    New-Item -ItemType Directory -Force $logDir | Out-Null
    Write-LogConsole 'setup-rea' 'Installing REA (npm rea-agents)'
    $installLog = Join-Path $logDir 'rea-install.log'
    $code = Invoke-Logged $npm @('install', '-g', 'rea-agents@latest', '--loglevel', 'error', '--logs-dir', $logDir) $installLog
    if ($code -ne 0) { throw "npm install rea-agents failed: exit code $code (log: $installLog)" }
    $reaPath = Get-ReaPath
    if (-not $reaPath) { throw "rea not found after install (npm global bin: $env:APPDATA\npm)" }
}

$version = ((& $reaPath --version) -join '').Trim()
if ($LASTEXITCODE -ne 0) { throw "rea --version failed: exit code $LASTEXITCODE" }
if (-not $version) { throw 'rea --version returned no version. Reinstall rea-agents' }

# REA registers mcpServers.rea (mcp_servers.rea in TOML/YAML) in each client's user
# config; the paths below follow REA's client configuration docs. An installed agent
# whose config has no rea entry still needs registration.
$xdgConfig = if ($env:XDG_CONFIG_HOME) { $env:XDG_CONFIG_HOME } else { "$env:USERPROFILE\.config" }
$claudeDir = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { $env:USERPROFILE }
$codexDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { "$env:USERPROFILE\.codex" }
$geminiHome = if ($env:GEMINI_CLI_HOME) { $env:GEMINI_CLI_HOME } else { $env:USERPROFILE }
$copilotHome = if ($env:COPILOT_HOME) { $env:COPILOT_HOME } else { "$env:USERPROFILE\.copilot" }
$hermesHome = if ($env:HERMES_HOME) { $env:HERMES_HOME } else { Join-Path $env:LOCALAPPDATA 'hermes' }
$junieHome = if ($env:JUNIE_HOME) { $env:JUNIE_HOME } else { "$env:USERPROFILE\.junie" }
$kiroHome = if ($env:KIRO_HOME) { $env:KIRO_HOME } else { "$env:USERPROFILE\.kiro" }
$jsonRea = '"rea"\s*:'
$reaClients = @(
    @{ Name = 'claude';   Exe = 'claude';   Configs = @((Join-Path $claudeDir '.claude.json')); Pattern = $jsonRea }
    @{ Name = 'codex';    Exe = 'codex';    Configs = @((Join-Path $codexDir 'config.toml')); Pattern = '(?m)^\s*\[mcp_servers\.rea(\]|\.)' }
    @{ Name = 'opencode'; Exe = 'opencode'; Configs = @((Join-Path $xdgConfig 'opencode\opencode.json'), (Join-Path $xdgConfig 'opencode\opencode.jsonc')); Pattern = $jsonRea }
    @{ Name = 'kilo';     Exe = 'kilo';     Configs = @((Join-Path $xdgConfig 'kilo\kilo.jsonc'), (Join-Path $xdgConfig 'kilo\kilo.json'), (Join-Path $xdgConfig 'kilo\opencode.json'), (Join-Path $xdgConfig 'kilo\opencode.jsonc'), (Join-Path $xdgConfig 'kilo\config.json')); Pattern = $jsonRea }
    @{ Name = 'gemini';   Exe = 'gemini';   Configs = @((Join-Path $geminiHome '.gemini\settings.json')); Pattern = $jsonRea }
    @{ Name = 'agy';      Exe = 'agy';      Configs = @("$env:USERPROFILE\.gemini\config\mcp_config.json"); Pattern = $jsonRea }
    @{ Name = 'cursor';   Exe = 'cursor';   Configs = @("$env:USERPROFILE\.cursor\mcp.json"); Pattern = $jsonRea }
    @{ Name = 'copilot';  Exe = 'copilot';  Configs = @((Join-Path $copilotHome 'mcp-config.json')); Pattern = $jsonRea }
    @{ Name = 'cline';    Exe = 'cline';    Configs = @("$env:USERPROFILE\.cline\data\settings\cline_mcp_settings.json"); Pattern = $jsonRea }
    @{ Name = 'devin';    Exe = 'devin';    Configs = @("$env:APPDATA\devin\mcp_config.json"); Pattern = $jsonRea }
    @{ Name = 'hermes';   Exe = 'hermes';   Configs = @((Join-Path $hermesHome 'config.yaml')); Pattern = '(?m)^\s+rea:\s*$' }
    @{ Name = 'junie';    Exe = 'junie';    Configs = @((Join-Path $junieHome 'mcp\mcp.json')); Pattern = $jsonRea }
    @{ Name = 'kiro-cli'; Exe = 'kiro-cli'; Configs = @((Join-Path $kiroHome 'settings\mcp.json')); Pattern = $jsonRea }
    @{ Name = 'freebuff'; Exe = 'freebuff'; Configs = @("$env:USERPROFILE\.agents\mcp.json"); Pattern = $jsonRea }
)
$detectedAgents = @()
$missingAgents = @()
foreach ($client in $reaClients) {
    if (-not (Get-AgentExePath $client.Exe)) { continue }
    $detectedAgents += $client.Name
    $registered = $false
    foreach ($configPath in $client.Configs) {
        if ((Test-Path -LiteralPath $configPath) -and ([IO.File]::ReadAllText($configPath) -match $client.Pattern)) { $registered = $true; break }
    }
    if (-not $registered) { $missingAgents += $client.Name }
}

if (-not $script:didWork -and $detectedAgents.Count -gt 0 -and $missingAgents.Count -eq 0) {
    Write-LogConsole 'setup-rea' "REA $version is already installed and registered, skipped"
    $global:SetupStepSkipped = $true
    return
}

# Register the MCP server and skill with every detected agent. Rerunning is safe:
# REA backs up existing config and keeps the registration pinned to this version.
Write-LogConsole 'setup-rea' "Registering the REA MCP server with the detected agents (REA $version)"
New-Item -ItemType Directory -Force $logDir | Out-Null
$setupLog = Join-Path $logDir 'rea-setup.log'
$code = Invoke-Logged $reaPath @('setup', '--yes', '--all-detected') $setupLog
if ($code -ne 0) { throw "rea setup failed: exit code $code (log: $setupLog)" }

Write-LogConsole 'setup-rea' "REA $version setup done: $reaPath"
Write-Host "Update: rea update, then rerun this step to refresh the registrations"
Write-Host "Restart the agents to load the REA MCP server"
