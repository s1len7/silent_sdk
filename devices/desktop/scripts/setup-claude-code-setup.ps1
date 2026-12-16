# Install the Claude Code Setup plugin (anthropics/claude-plugins-official) for Claude Code.
# The plugin analyzes a codebase and recommends Claude Code automations (hooks, skills,
# MCP servers, subagents, slash commands). It is read-only and Claude Code only.
# Run as admin after Claude Code is installed.
# Docs: https://github.com/anthropics/claude-plugins-official/tree/main/plugins/claude-code-setup

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-agent-detect.ps1')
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
function Invoke-Captured {
    param([string]$File, [string[]]$Arguments)
    $stdout = [IO.Path]::GetTempFileName()
    $stderr = [IO.Path]::GetTempFileName()
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $File @Arguments 1> $stdout 2> $stderr
        $code = $LASTEXITCODE
        $outText = if (Test-Path $stdout) { Get-Content $stdout -Raw -ErrorAction SilentlyContinue } else { '' }
        $errText = if (Test-Path $stderr) { Get-Content $stderr -Raw -ErrorAction SilentlyContinue } else { '' }
        [pscustomobject]@{ Code = $code; Out = "$outText"; Err = "$errText" }
    } finally {
        $ErrorActionPreference = $previous
        Remove-Item $stdout, $stderr -Force -ErrorAction SilentlyContinue
    }
}

# Run an installer, show its output, and append it to the install log
function Invoke-Logged {
    param([string]$File, [string[]]$Arguments)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $File @Arguments 2>&1 | ForEach-Object {
            Write-Host $_
            $_ | Out-File -FilePath $installLog -Append -Encoding utf8
        }
        return $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previous
    }
}

function Test-PluginInstalled {
    param([string]$Claude)
    $result = Invoke-Captured $Claude @('plugin', 'list')
    return ($result.Out + $result.Err) -match [regex]::Escape($pluginId)
}

$claudeHome = Join-Path $HOME '.claude'
if (-not (Test-Path $claudeHome) -and -not (Get-AgentExePath 'claude')) {
    Write-Host "Claude Code is not installed (no command or config folder), registration skipped"
    $global:SetupStepSkipped = $true
    return
}
$claude = Get-ClaudePath
if (-not $claude) { throw 'claude command not found. Run the Claude Code setup step first' }

if (Test-PluginInstalled $claude) {
    Write-Host "Claude Code Setup plugin is already installed, skipped: $pluginId"
    $global:SetupStepSkipped = $true
    return
}

Write-Host "Installing the Claude Code Setup plugin ($pluginId)"
$code = Invoke-Logged $claude @('plugin', 'marketplace', 'add', $marketplace)
if ($code -ne 0) { throw "claude plugin marketplace add $marketplace failed: exit code $code (log: $installLog)" }
# -y is needed because setup runs without a TTY when a plugin declares an install command
$code = Invoke-Logged $claude @('plugin', 'install', $pluginId, '-y')
if ($code -ne 0) { throw "claude plugin install $pluginId failed: exit code $code (log: $installLog)" }
if (-not (Test-PluginInstalled $claude)) {
    throw "$pluginId was not listed after installing it (log: $installLog)"
}
Write-Host "Claude Code Setup plugin installed: $pluginId"
Write-Host 'Ask Claude Code to recommend automations for a project. Restart Claude Code if it was already running'
