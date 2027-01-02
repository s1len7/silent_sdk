# Install the Claude Code Setup plugin (anthropics/claude-plugins-official) for Claude Code.
# The plugin analyzes a codebase and recommends Claude Code automations (hooks, skills,
# MCP servers, subagents, slash commands). It is read-only and Claude Code only.
# Run as admin after Claude Code is installed.
# Docs: https://github.com/anthropics/claude-plugins-official/tree/main/plugins/claude-code-setup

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
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-agent-detect.ps1')
. (Join-Path $PSScriptRoot 'lib-addon.ps1')
$installLog = Join-Path $logDir 'claude-code-setup-install.log'
$env:DISABLE_TELEMETRY = '1'

$pluginId = 'claude-code-setup@claude-plugins-official'
$marketplace = 'anthropics/claude-plugins-official'

function Get-ClaudePath {
    foreach ($candidate in 'claude.exe', 'claude.cmd', 'claude') {
        $command = Get-Command $candidate -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    $localBin = Join-Path $HOME '.local\bin\claude.exe'
    if (Test-Path $localBin) { return $localBin }
    return $null
}

# Run a command and capture stdout and stderr separately
# Run an installer, show its output, and append it to the install log
function Test-PluginInstalled {
    param([string]$Claude)
    $result = Invoke-Captured $Claude @('plugin', 'list', '--json') -WorkingDirectory $repoRoot
    if ($result.Code -ne 0 -or -not $result.Out.Trim()) { return $false }
    try {
        $items = $result.Out | ConvertFrom-Json
        return @($items | Where-Object { $_.id -eq $pluginId -and $_.scope -eq 'project' }).Count -gt 0
    } catch { return $false }
}

$claudeHome = Join-Path $HOME '.claude'
if (-not (Test-Path $claudeHome) -and -not (Get-AgentExePath 'claude')) {
    Write-LogConsole 'setup-claude-code-setup' "Claude Code is not installed (no command or config folder), registration skipped"
    $global:SetupStepSkipped = $true
    return
}
$claude = Get-ClaudePath
if (-not $claude) { throw 'claude command not found. Run the Claude Code setup step first' }

if (Test-PluginInstalled $claude) {
    Write-LogConsole 'setup-claude-code-setup' "Claude Code Setup plugin is already installed, skipped: $pluginId"
    $global:SetupStepSkipped = $true
    return
}

Write-LogConsole 'setup-claude-code-setup' "Installing the Claude Code Setup plugin ($pluginId)"
$code = Invoke-Logged $claude @('plugin', 'marketplace', 'add', $marketplace, '--scope', 'project') -WorkingDirectory $repoRoot
if ($code -ne 0) { throw "claude plugin marketplace add $marketplace failed: exit code $code (log: $installLog)" }
# -y is needed because setup runs without a TTY when a plugin declares an install command
$code = Invoke-Logged $claude @('plugin', 'install', $pluginId, '--scope', 'project', '-y') -WorkingDirectory $repoRoot
if ($code -ne 0) { throw "claude plugin install $pluginId failed: exit code $code (log: $installLog)" }
if (-not (Test-PluginInstalled $claude)) {
    throw "$pluginId was not listed after installing it (log: $installLog)"
}
Write-LogConsole 'setup-claude-code-setup' "Claude Code Setup plugin installed: $pluginId"
Write-Host 'Ask Claude Code to recommend automations for a project. Restart Claude Code if it was already running'
