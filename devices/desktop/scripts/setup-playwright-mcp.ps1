# Register the Playwright MCP server (playwright) with the AI agents on this PC.
# Browser automation through accessibility snapshots. Playwright downloads its own browser
# on first use, so Google Chrome does not need to be installed.
# OpenCode, Claude Code, Codex, Gemini CLI and OpenClaw use their own mcp add commands; Kilo only
# has an interactive mcp add, so its config file gets the entry directly. Devin CLI gets the
# entry in %APPDATA%\devin\mcp_config.json directly.
# The server runs as npx -y @playwright/mcp@latest, so Node.js must be installed.
# Docs: https://github.com/microsoft/playwright-mcp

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
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-agent-detect.ps1')
. (Join-Path $PSScriptRoot 'lib-addon.ps1')
$script:McpModule = 'setup-playwright-mcp'
. (Join-Path $PSScriptRoot 'lib-mcp-register.ps1')
$installLog = Join-Path $logDir 'playwright-mcp-install.log'
$env:DISABLE_TELEMETRY = '1'

# Node.js and the npm global bin in this session too (a fresh install only updates PATH for new processes)
foreach ($dir in "$env:ProgramFiles\nodejs", "$env:LOCALAPPDATA\Programs\nodejs", "$env:APPDATA\npm") {
    if ((Test-Path $dir) -and (($env:Path -split ';') -notcontains $dir)) { $env:Path = "$dir;$env:Path" }
}

$serverName = 'playwright'
$mcpCommand = @('npx', '-y', '@playwright/mcp@latest')
$kiloConfig = "$HOME\.config\kilo\kilo.jsonc"

$script:didWork = $false
$failures = @()

# Run a command and capture stdout and stderr separately (some CLIs list on stderr)
# Run an installer, show its output, and append it to the install log
# True when the agent's mcp list mentions the server (a list command may exit non-zero when a



$npx = Get-CommandPath 'npx'
if (-not $npx) { throw 'npx not found. Run setup-nodejs.ps1 first to install Node.js' }

# Devin CLI reads user MCP servers from %APPDATA%\devin\mcp_config.json, mcpServers key,

# Claude Code
$claudeHome = "$HOME\.claude"
if (-not (Test-Path $claudeHome) -and -not (Get-AgentExePath 'claude')) {
    Write-LogConsole 'setup-playwright-mcp' "Claude Code is not installed (no command or config folder), registration skipped"
} else {
    $claude = Get-AgentExePath 'claude'
    if (-not $claude) {
        $failures += 'Claude Code: claude command not found. Run the Claude Code setup step first'
    } else {
        try { Register-Mcp 'Claude Code' $claude (@('mcp', 'add', '--scope', 'user', $serverName, '--') + $mcpCommand) }
        catch { $failures += "Claude Code: $($_.Exception.Message)" }
    }
}

# OpenCode (mcp add is interactive only, so the entry is written into its config file)
$openCodeConfig = "$HOME\.config\opencode\opencode.json"
if (-not (Test-Path "$HOME\.config\opencode") -and -not (Get-AgentExePath 'opencode')) {
    Write-LogConsole 'setup-playwright-mcp' "OpenCode is not installed (no command or config folder), registration skipped"
} elseif (Test-McpListed $null $openCodeConfig) {
    Write-LogConsole 'setup-playwright-mcp' "OpenCode: $serverName MCP is already registered"
} else {
    try {
        Add-ConfigEntry $openCodeConfig 'https://opencode.ai/config.json'
        if (-not (Test-McpListed $null $openCodeConfig)) { throw "$serverName was not listed after adding it" }
        $script:didWork = $true
        Write-LogConsole 'setup-playwright-mcp' "OpenCode: registered the $serverName MCP server"
    } catch {
        $failures += "OpenCode: $($_.Exception.Message)"
    }
}

# Codex
$codexHome = "$HOME\.codex"
if (-not (Test-Path $codexHome) -and -not (Get-AgentExePath 'codex')) {
    Write-LogConsole 'setup-playwright-mcp' "Codex CLI is not installed (no command or config folder), registration skipped"
} else {
    $codex = Get-AgentExePath 'codex'
    if (-not $codex) {
        $failures += 'Codex: codex command not found. Run setup-codex-cli.ps1 first'
    } else {
        try { Register-Mcp 'Codex' $codex (@('mcp', 'add', $serverName, '--') + $mcpCommand) }
        catch { $failures += "Codex: $($_.Exception.Message)" }
    }
}

# Gemini CLI
$geminiHome = "$HOME\.gemini"
if (-not (Test-Path $geminiHome) -and -not (Get-AgentExePath 'gemini')) {
    Write-LogConsole 'setup-playwright-mcp' "Gemini CLI is not installed (no command or config folder), registration skipped"
} else {
    $gemini = Get-AgentExePath 'gemini'
    if (-not $gemini) {
        $failures += 'Gemini CLI: gemini command not found. Run setup-gemini-cli.ps1 first'
    } else {
        try { Register-Mcp 'Gemini CLI' $gemini (@('mcp', 'add', '-s', 'user', $serverName) + $mcpCommand) "$HOME\.gemini\settings.json" }
        catch { $failures += "Gemini CLI: $($_.Exception.Message)" }
    }
}

# Kilo
$kiloHome = "$HOME\.config\kilo"
if (-not (Test-Path $kiloHome) -and -not (Get-AgentExePath 'kilo')) {
    Write-LogConsole 'setup-playwright-mcp' "Kilo is not installed (no command or config folder), registration skipped"
} else {
    $kilo = Get-AgentExePath 'kilo'
    if (-not $kilo) {
        $failures += 'Kilo: kilo command not found. Run setup-kilo-cli.ps1 first'
    } elseif (Test-McpListed $kilo $kiloConfig) {
        Write-LogConsole 'setup-playwright-mcp' "Kilo: $serverName MCP is already registered"
    } else {
        try {
            Add-ConfigEntry $kiloConfig 'https://app.kilo.ai/config.json'
            if (-not (Test-McpListed $kilo $kiloConfig)) { throw "$serverName was not listed after adding it" }
            $script:didWork = $true
            Write-LogConsole 'setup-playwright-mcp' "Kilo: registered the $serverName MCP server"
        } catch {
            $failures += "Kilo: $($_.Exception.Message)"
        }
    }
}

# Devin CLI (no mcp add command is used; the entry goes into its mcp_config.json)
$devinHome = "$env:APPDATA\devin"
$devinConfig = "$devinHome\mcp_config.json"
if (-not (Test-Path $devinHome) -and -not (Get-AgentExePath 'devin')) {
    Write-LogConsole 'setup-playwright-mcp' "Devin CLI is not installed (no command or config folder), registration skipped"
} elseif (-not (Get-AgentExePath 'devin')) {
    $failures += 'Devin CLI: devin command not found. Run setup-devin-cli.ps1 first'
} elseif (Test-McpListed $null $devinConfig) {
    Write-LogConsole 'setup-playwright-mcp' "Devin CLI: $serverName MCP is already registered"
} else {
    try {
        Add-DevinMcpEntry $devinConfig
        if (-not (Test-McpListed $null $devinConfig)) { throw "$serverName was not listed after adding it" }
        Write-LogConsole 'setup-playwright-mcp' "Devin CLI: registered the $serverName MCP server"
        $script:didWork = $true
    } catch {
        $failures += "Devin CLI: $($_.Exception.Message)"
    }
}

# OpenClaw (its Gateway runs in the background, so add must skip the probe)
$openClawHome = "$HOME\.openclaw"
if (-not (Test-Path $openClawHome) -and -not (Get-AgentExePath 'openclaw')) {
    Write-LogConsole 'setup-playwright-mcp' "OpenClaw is not installed (no command or config folder), registration skipped"
} else {
    $openClaw = Get-AgentExePath 'openclaw'
    if (-not $openClaw) {
        # Only the Companion config folder is here; the Gateway runs on the NAS, so there is no local command
        Write-LogConsole 'setup-playwright-mcp' "OpenClaw command not found (remote Gateway), registration skipped"
    } else {
        try {
            Register-Mcp 'OpenClaw' $openClaw (@('mcp', 'add', $serverName, '--command', $mcpCommand[0]) + @($mcpCommand[1..($mcpCommand.Count - 1)] | ForEach-Object { '--arg'; $_ }) + @('--no-probe'))
        } catch { $failures += "OpenClaw: $($_.Exception.Message)" }
    }
}

# Table agents (Hermes, Antigravity, Junie, Copilot, Kiro, Cline, Cursor)
$failures += Register-McpExtraAgent

if ($failures) {
    throw ($failures -join '; ')
}
if (-not $script:didWork) {
    Write-LogConsole 'setup-playwright-mcp' 'The Playwright MCP server is already registered for the installed agents, skipped'
    $global:SetupStepSkipped = $true
    return
}
Write-LogConsole 'setup-playwright-mcp' "Agent MCP setup done (log: $installLog)"
