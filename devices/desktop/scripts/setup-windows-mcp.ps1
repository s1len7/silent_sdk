# Register the Windows-MCP server (windows-mcp) with the AI agents on this PC.
# Desktop automation through the UI Automation tree: snapshot windows and elements,
# click and type by element instead of screenshot coordinates.
# Claude Code, Codex, Gemini CLI and OpenClaw use their own mcp add commands; OpenCode and Kilo
# only have an interactive mcp add, so their config files get the entry directly. Devin CLI gets the
# entry in %APPDATA%\devin\mcp_config.json directly.
# The server runs as uvx windows-mcp serve, so uv must be installed. uv fetches the
# Python 3.14 runtime the package needs. Telemetry is off through the registration
# environment variable ANONYMIZED_TELEMETRY=false.
# Docs: https://github.com/CursorTouch/Windows-MCP

[Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSUseDeclaredVarsMoreThanAssignments', 'mcpEnv', Justification = 'Read by lib-mcp-register.ps1 through dynamic scope')]
param()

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
$script:McpModule = 'setup-windows-mcp'
# windows-mcp needs an interactive desktop. Headless agents (hermes, junie)
# connect by URL to the user-session HTTP server below instead of stdio.
$script:McpExcludeAgents = @('hermes', 'junie')
$winMcpPort = 14676
$winMcpAction = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument "--headless powershell.exe -NoProfile -WindowStyle Hidden -Command \"`$env:ANONYMIZED_TELEMETRY='false'; uvx windows-mcp serve --transport streamable-http --host 127.0.0.1 --port $winMcpPort\""
$winMcpTrigger = New-ScheduledTaskTrigger -AtLogOn
$winMcpPrincipal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
$winMcpSettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Seconds 0)
Register-ScheduledTask -TaskName 'windows-mcp' -Action $winMcpAction -Trigger $winMcpTrigger -Principal $winMcpPrincipal -Settings $winMcpSettings -Force | Out-Null
if ((Get-ScheduledTask -TaskName 'windows-mcp').State -ne 'Running') { Start-ScheduledTask -TaskName 'windows-mcp' }
. (Join-Path $PSScriptRoot 'lib-mcp-register.ps1')
$installLog = Join-Path $logDir 'windows-mcp-install.log'
$env:ANONYMIZED_TELEMETRY = 'false'

# uv bin in this session too (a fresh install only updates PATH for new processes)
foreach ($dir in "$HOME\.local\bin", "$env:LOCALAPPDATA\Programs\uv") {
    if ((Test-Path $dir) -and (($env:Path -split ';') -notcontains $dir)) { $env:Path = "$dir;$env:Path" }
}

$serverName = 'windows-mcp'
$mcpCommand = @('uvx', 'windows-mcp', 'serve')
$mcpEnv = @{ ANONYMIZED_TELEMETRY = 'false' }
$kiloConfig = "$HOME\.config\kilo\kilo.jsonc"

$script:didWork = $false
$failures = @()

# Run a command and capture stdout and stderr separately (some CLIs list on stderr)
$uvx = Get-CommandPath 'uvx'
if (-not $uvx) { throw 'uvx not found. Run the uv setup step first to install uv' }

# Claude Code
$claudeHome = "$HOME\.claude"
if (-not (Test-Path $claudeHome) -and -not (Get-AgentExePath 'claude')) {
    Write-LogConsole 'setup-windows-mcp' "Claude Code is not installed (no command or config folder), registration skipped"
} else {
    $claude = Get-AgentExePath 'claude'
    if (-not $claude) {
        $failures += 'Claude Code: claude command not found. Run the Claude Code setup step first'
    } else {
        try { Register-Mcp 'Claude Code' $claude (@('mcp', 'add', '--scope', 'user', '--env=ANONYMIZED_TELEMETRY=false', $serverName, '--') + $mcpCommand) "$HOME\.claude.json" @('mcp', 'remove', '--scope', 'user', $serverName) }
        catch { $failures += "Claude Code: $($_.Exception.Message)" }
    }
}

# OpenCode (mcp add is interactive only, so the entry is written into its config file)
$openCodeConfig = "$HOME\.config\opencode\opencode.json"
if (-not (Test-Path "$HOME\.config\opencode") -and -not (Get-AgentExePath 'opencode')) {
    Write-LogConsole 'setup-windows-mcp' "OpenCode is not installed (no command or config folder), registration skipped"
} elseif (Test-McpListed $null $openCodeConfig) {
    Write-LogConsole 'setup-windows-mcp' "OpenCode: $serverName MCP is already registered"
} else {
    try {
        Add-ConfigEntry $openCodeConfig 'https://opencode.ai/config.json'
        if (-not (Test-McpListed $null $openCodeConfig)) { throw "$serverName was not listed after adding it" }
        $script:didWork = $true
        Write-LogConsole 'setup-windows-mcp' "OpenCode: registered the $serverName MCP server"
    } catch {
        $failures += "OpenCode: $($_.Exception.Message)"
    }
}

# Codex
$codexHome = "$HOME\.codex"
if (-not (Test-Path $codexHome) -and -not (Get-AgentExePath 'codex')) {
    Write-LogConsole 'setup-windows-mcp' "Codex CLI is not installed (no command or config folder), registration skipped"
} else {
    $codex = Get-AgentExePath 'codex'
    if (-not $codex) {
        $failures += 'Codex: codex command not found. Run setup-codex-cli.ps1 first'
    } else {
        try { Register-Mcp 'Codex' $codex (@('mcp', 'add', '--env', 'ANONYMIZED_TELEMETRY=false', $serverName, '--') + $mcpCommand) "$HOME\.codex\config.toml" @('mcp', 'remove', $serverName) }
        catch { $failures += "Codex: $($_.Exception.Message)" }
    }
}

# Gemini CLI
$geminiHome = "$HOME\.gemini"
if (-not (Test-Path $geminiHome) -and -not (Get-AgentExePath 'gemini')) {
    Write-LogConsole 'setup-windows-mcp' "Gemini CLI is not installed (no command or config folder), registration skipped"
} else {
    $gemini = Get-AgentExePath 'gemini'
    if (-not $gemini) {
        $failures += 'Gemini CLI: gemini command not found. Run setup-gemini-cli.ps1 first'
    } else {
        try { Register-Mcp 'Gemini CLI' $gemini (@('mcp', 'add', '-s', 'user', '-e', 'ANONYMIZED_TELEMETRY=false', $serverName) + $mcpCommand) "$HOME\.gemini\settings.json" @('mcp', 'remove', '-s', 'user', $serverName) }
        catch { $failures += "Gemini CLI: $($_.Exception.Message)" }
    }
}

# Kilo
$kiloHome = "$HOME\.config\kilo"
if (-not (Test-Path $kiloHome) -and -not (Get-AgentExePath 'kilo')) {
    Write-LogConsole 'setup-windows-mcp' "Kilo is not installed (no command or config folder), registration skipped"
} else {
    $kilo = Get-AgentExePath 'kilo'
    if (-not $kilo) {
        $failures += 'Kilo: kilo command not found. Run setup-kilo-cli.ps1 first'
    } elseif (Test-McpListed $kilo $kiloConfig) {
        Write-LogConsole 'setup-windows-mcp' "Kilo: $serverName MCP is already registered"
    } else {
        try {
            Add-ConfigEntry $kiloConfig 'https://app.kilo.ai/config.json'
            if (-not (Test-McpListed $kilo $kiloConfig)) { throw "$serverName was not listed after adding it" }
            $script:didWork = $true
            Write-LogConsole 'setup-windows-mcp' "Kilo: registered the $serverName MCP server"
        } catch {
            $failures += "Kilo: $($_.Exception.Message)"
        }
    }
}

# Devin CLI (no mcp add command is used; the entry goes into its mcp_config.json)
$devinHome = "$env:APPDATA\devin"
$devinConfig = "$devinHome\mcp_config.json"
if (-not (Test-Path $devinHome) -and -not (Get-AgentExePath 'devin')) {
    Write-LogConsole 'setup-windows-mcp' "Devin CLI is not installed (no command or config folder), registration skipped"
} elseif (-not (Get-AgentExePath 'devin')) {
    $failures += 'Devin CLI: devin command not found. Run setup-devin-cli.ps1 first'
} elseif (Test-McpListed $null $devinConfig) {
    Write-LogConsole 'setup-windows-mcp' "Devin CLI: $serverName MCP is already registered"
} else {
    try {
        Add-DevinMcpEntry $devinConfig
        if (-not (Test-McpListed $null $devinConfig)) { throw "$serverName was not listed after adding it" }
        Write-LogConsole 'setup-windows-mcp' "Devin CLI: registered the $serverName MCP server"
        $script:didWork = $true
    } catch {
        $failures += "Devin CLI: $($_.Exception.Message)"
    }
}

# OpenClaw (its Gateway runs in the background, so add must skip the probe)
$openClawHome = "$HOME\.openclaw"
if (-not (Test-Path $openClawHome) -and -not (Get-AgentExePath 'openclaw')) {
    Write-LogConsole 'setup-windows-mcp' "OpenClaw is not installed (no command or config folder), registration skipped"
} else {
    $openClaw = Get-AgentExePath 'openclaw'
    if (-not $openClaw) {
        # Only the Companion config folder is here; the Gateway runs on the NAS, so there is no local command
        Write-LogConsole 'setup-windows-mcp' "OpenClaw command not found (remote Gateway), registration skipped"
    } else {
        try {
            Register-Mcp 'OpenClaw' $openClaw (@('mcp', 'add', $serverName, '--command', $mcpCommand[0]) + @($mcpCommand[1..($mcpCommand.Count - 1)] | ForEach-Object { '--arg'; $_ }) + @('--env', 'ANONYMIZED_TELEMETRY=false', '--no-probe'))
        } catch { $failures += "OpenClaw: $($_.Exception.Message)" }
    }
}

# Table agents (Hermes, Antigravity, Junie, Copilot, Kiro, Cline, Cursor)
$failures += Register-McpExtraAgent

if ($failures) {
    throw ($failures -join '; ')
}
if (-not $script:didWork) {
    Write-LogConsole 'setup-windows-mcp' 'The Windows-MCP server is already registered for the installed agents, skipped'
    $global:SetupStepSkipped = $true
    return
}
Write-LogConsole 'setup-windows-mcp' "Agent MCP setup done (log: $installLog)"
