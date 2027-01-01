# Register the official GitHub MCP server (github) with AI agents on this PC.
# Uses the official Docker image ghcr.io/github/github-mcp-server
# (note: npm @modelcontextprotocol/server-github is deprecated since April 2025).
# Auth: reads GITHUB_PERSONAL_ACCESS_TOKEN from environment (never hardcoded or printed).
# Docs: https://github.com/github/github-mcp-server
# Telemetry: none (local stdio Docker container; no analytics/tracking flag).
# Ads: none (official open-source server, no advertising).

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

. (Join-Path $PSScriptRoot 'lib-agent-detect.ps1')
. (Join-Path $PSScriptRoot 'lib-addon.ps1')

$serverName = 'github'
$dockerImage = 'ghcr.io/github/github-mcp-server'
$mcpCommand = @('docker', 'run', '-i', '--rm', '-e', 'GITHUB_PERSONAL_ACCESS_TOKEN', $dockerImage)

$docker = Get-CommandPath 'docker'
if (-not $docker) {
    # A missing prerequisite is not "already set up": report it clearly and do not set the SKIP flag
    Write-LogConsole 'setup-github-mcp' 'docker not found: install Docker Desktop first (setup-docker.ps1), then rerun this step'
    throw 'docker not found (the github MCP server runs in the ghcr.io/github/github-mcp-server Docker image)'
}

$script:didWork = $false
$failures = @()

function Test-GithubMcpListed {
    param([string]$File, [string]$ConfigPath)
    if ($ConfigPath) {
        return ((Test-Path $ConfigPath) -and ([IO.File]::ReadAllText($ConfigPath).IndexOf(('"' + $serverName + '"'), [StringComparison]::Ordinal) -ge 0))
    }
    $result = Invoke-Captured $File @('mcp', 'list')
    $text = "$($result.Out)`n$($result.Err)"
    return ($text.IndexOf($serverName, [StringComparison]::Ordinal) -ge 0)
}

function Register-GithubMcp {
    param([string]$Label, [string]$File, [string[]]$Arguments, [string]$ConfigPath)
    if (Test-GithubMcpListed $File $ConfigPath) {
        Write-LogConsole 'setup-github-mcp' "$Label`: $serverName MCP is already registered"
        return
    }
    $code = Invoke-Logged $File $Arguments
    Assert-ExitCode $code "$Label mcp add"
    if (-not (Test-GithubMcpListed $File $ConfigPath)) { throw "$serverName was not listed after adding it" }
    $script:didWork = $true
    Write-LogConsole 'setup-github-mcp' "$Label`: registered the $serverName MCP server"
}

$clientCount = 0

$claude = Get-CommandPath 'claude'
if ($claude) {
    $clientCount += 1
    try {
        Register-GithubMcp 'Claude Code' $claude (@('mcp', 'add', '--scope', 'user', $serverName, '-e', 'GITHUB_PERSONAL_ACCESS_TOKEN', '--') + $mcpCommand) ''
    } catch {
        $failures += "Claude Code: $($_.Exception.Message)"
    }
}

$codex = Get-CommandPath 'codex'
if ($codex) {
    $clientCount += 1
    try {
        Register-GithubMcp 'Codex' $codex (@('mcp', 'add', $serverName, '--env', 'GITHUB_PERSONAL_ACCESS_TOKEN', '--') + $mcpCommand) ''
    } catch {
        $failures += "Codex: $($_.Exception.Message)"
    }
}

$gemini = Get-CommandPath 'gemini'
if ($gemini) {
    $clientCount += 1
    try {
        Register-GithubMcp 'Gemini CLI' $gemini (@('mcp', 'add', '--scope', 'user', '-e', 'GITHUB_PERSONAL_ACCESS_TOKEN', $serverName) + $mcpCommand) "$HOME\.gemini\settings.json"
    } catch {
        $failures += "Gemini CLI: $($_.Exception.Message)"
    }
}

if ($failures.Count -gt 0) {
    throw ("GitHub MCP registration failed: " + ($failures -join '; '))
}

if ($clientCount -eq 0) {
    throw 'No supported agent CLI found (claude, codex, gemini): GitHub MCP registration skipped'
}

if (-not $script:didWork) {
    Write-LogConsole 'setup-github-mcp' 'github MCP is already registered for the detected agents, skipped'
    $global:SetupStepSkipped = $true
    return
}

Write-LogConsole 'setup-github-mcp' 'GitHub MCP setup done'
