# Register the Playwright MCP server (playwright) with the AI agents on this PC.
# Browser automation through accessibility snapshots. Playwright downloads its own browser
# on first use, so Google Chrome does not need to be installed.
# OpenCode, Claude Code, Codex, Gemini CLI and OpenClaw use their own mcp add commands; Kilo only
# has an interactive mcp add, so its config file gets the entry directly. Devin CLI gets the
# entry in %APPDATA%\devin\mcp_config.json directly.
# The server runs as npx -y @playwright/mcp@latest, so Node.js must be installed.
# Docs: https://github.com/microsoft/playwright-mcp

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-agent-detect.ps1')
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

function Get-CommandPath {
    param([string]$Name)
    foreach ($candidate in @("$Name.cmd", "$Name.exe", $Name)) {
        $command = Get-Command $candidate -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    return $null
}

# Run a command and capture stdout and stderr separately (some CLIs list on stderr)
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

function Assert-ExitCode {
    param([int]$Code, [string]$What)
    if ($Code -ne 0) { throw "$What failed: exit code $Code (log: $installLog)" }
}

# True when the agent's mcp list mentions the server (a list command may exit non-zero when a
# server cannot connect, so only its output is checked)
function Test-McpListed {
    param([string]$File, [string]$ConfigPath)
    # OpenCode, Gemini CLI and Kilo list commands do not reliably show user-scope servers
    # (untrusted folder suppression, background service), so their config file is checked
    if ($ConfigPath) {
        return ((Test-Path $ConfigPath) -and ([IO.File]::ReadAllText($ConfigPath).IndexOf(('"' + $serverName + '"'), [StringComparison]::Ordinal) -ge 0))
    }
    $result = Invoke-Captured $File @('mcp', 'list')
    $text = "$($result.Out)`n$($result.Err)"
    return ($text.IndexOf($serverName, [StringComparison]::Ordinal) -ge 0)
}

# Register the server with one agent through its mcp add command, then check the list
function Register-Mcp {
    param([string]$Label, [string]$File, [string[]]$Arguments, [string]$ConfigPath)
    if (Test-McpListed $File $ConfigPath) {
        Write-Host "$Label`: $serverName MCP is already registered"
        return
    }
    $code = Invoke-Logged $File $Arguments
    Assert-ExitCode $code "$Label mcp add"
    if (-not (Test-McpListed $File $ConfigPath)) { throw "$serverName was not listed after adding it" }
    $script:didWork = $true
    Write-Host "$Label`: registered the $serverName MCP server"
}

# Kilo and OpenCode only offer an interactive mcp add, so the entry is written into the config file
function Add-ConfigEntry {
    param([string]$ConfigPath, [string]$Schema)
    # Node parses the config because ConvertFrom-Json rejects the duplicate
    # case-insensitive permission keys Kilo writes into kilo.jsonc
    $node = Get-CommandPath 'node'
    if (-not $node) { throw 'node not found. Run setup-nodejs.ps1 first to install Node.js' }
    New-Item -ItemType Directory -Force (Split-Path $ConfigPath) | Out-Null
    $scriptFile = [IO.Path]::Combine($env:TEMP, 'add-kilo-mcp.js')
    $js = @'
const fs = require('fs');
const [configPath, schema, name, ...command] = process.argv.slice(2);
let config = { $schema: schema };
if (fs.existsSync(configPath) && fs.readFileSync(configPath, 'utf8').trim()) {
  try { config = JSON.parse(fs.readFileSync(configPath, 'utf8')); }
  catch (e) { console.error('Invalid JSON in ' + configPath + ': ' + e.message); process.exit(1); }
}
config.mcp = config.mcp || {};
config.mcp[name] = { type: 'local', command, enabled: true };
fs.writeFileSync(configPath, JSON.stringify(config, null, 2) + String.fromCharCode(10));
'@
    [IO.File]::WriteAllText($scriptFile, $js, (New-Object Text.UTF8Encoding($false)))
    try {
        $code = Invoke-Logged $node (@($scriptFile, $ConfigPath, $Schema, $serverName) + $mcpCommand)
        Assert-ExitCode $code 'config update'
    } finally {
        Remove-Item $scriptFile -Force -ErrorAction SilentlyContinue
    }
}

$npx = Get-CommandPath 'npx'
if (-not $npx) { throw 'npx not found. Run setup-nodejs.ps1 first to install Node.js' }

# Devin CLI reads user MCP servers from %APPDATA%\devin\mcp_config.json, mcpServers key,
# local command form: { command, args }. Other servers in the file are kept.
function Add-DevinMcpEntry {
    param([string]$ConfigPath)
    $config = $null
    if (Test-Path $ConfigPath) {
        $text = [IO.File]::ReadAllText($ConfigPath)
        if ($text.Trim()) {
            try { $config = $text | ConvertFrom-Json }
            catch { throw "Invalid JSON in $ConfigPath, fix or remove it: $($_.Exception.Message)" }
        }
    }
    if (-not $config) { $config = [pscustomobject]@{} }
    $servers = if ($config.mcpServers) { $config.mcpServers } else { [pscustomobject]@{} }
    $entry = [pscustomobject]@{ command = $mcpCommand[0]; args = @($mcpCommand[1..($mcpCommand.Count - 1)]) }
    $servers | Add-Member -NotePropertyName $serverName -NotePropertyValue $entry -Force
    $config | Add-Member -NotePropertyName mcpServers -NotePropertyValue $servers -Force
    New-Item -ItemType Directory -Force (Split-Path $ConfigPath) | Out-Null
    [IO.File]::WriteAllText($ConfigPath, ($config | ConvertTo-Json -Depth 20), (New-Object Text.UTF8Encoding($false)))
}

# Claude Code
$claudeHome = "$HOME\.claude"
if (-not (Test-Path $claudeHome) -and -not (Get-AgentExePath 'claude')) {
    Write-Host "Claude Code is not installed (no command or config folder), registration skipped"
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
    Write-Host "OpenCode is not installed (no command or config folder), registration skipped"
} elseif (Test-McpListed $null $openCodeConfig) {
    Write-Host "OpenCode: $serverName MCP is already registered"
} else {
    try {
        Add-ConfigEntry $openCodeConfig 'https://opencode.ai/config.json'
        if (-not (Test-McpListed $null $openCodeConfig)) { throw "$serverName was not listed after adding it" }
        $script:didWork = $true
        Write-Host "OpenCode: registered the $serverName MCP server"
    } catch {
        $failures += "OpenCode: $($_.Exception.Message)"
    }
}

# Codex
$codexHome = "$HOME\.codex"
if (-not (Test-Path $codexHome) -and -not (Get-AgentExePath 'codex')) {
    Write-Host "Codex CLI is not installed (no command or config folder), registration skipped"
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
    Write-Host "Gemini CLI is not installed (no command or config folder), registration skipped"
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
    Write-Host "Kilo is not installed (no command or config folder), registration skipped"
} else {
    $kilo = Get-AgentExePath 'kilo'
    if (-not $kilo) {
        $failures += 'Kilo: kilo command not found. Run setup-kilo-cli.ps1 first'
    } elseif (Test-McpListed $kilo $kiloConfig) {
        Write-Host "Kilo: $serverName MCP is already registered"
    } else {
        try {
            Add-ConfigEntry $kiloConfig 'https://app.kilo.ai/config.json'
            if (-not (Test-McpListed $kilo $kiloConfig)) { throw "$serverName was not listed after adding it" }
            $script:didWork = $true
            Write-Host "Kilo: registered the $serverName MCP server"
        } catch {
            $failures += "Kilo: $($_.Exception.Message)"
        }
    }
}

# Devin CLI (no mcp add command is used; the entry goes into its mcp_config.json)
$devinHome = "$env:APPDATA\devin"
$devinConfig = "$devinHome\mcp_config.json"
if (-not (Test-Path $devinHome) -and -not (Get-AgentExePath 'devin')) {
    Write-Host "Devin CLI is not installed (no command or config folder), registration skipped"
} elseif (-not (Get-AgentExePath 'devin')) {
    $failures += 'Devin CLI: devin command not found. Run setup-devin-cli.ps1 first'
} elseif (Test-McpListed $null $devinConfig) {
    Write-Host "Devin CLI: $serverName MCP is already registered"
} else {
    try {
        Add-DevinMcpEntry $devinConfig
        if (-not (Test-McpListed $null $devinConfig)) { throw "$serverName was not listed after adding it" }
        Write-Host "Devin CLI: registered the $serverName MCP server"
        $script:didWork = $true
    } catch {
        $failures += "Devin CLI: $($_.Exception.Message)"
    }
}

# OpenClaw (its Gateway runs in the background, so add must skip the probe)
$openClawHome = "$HOME\.openclaw"
if (-not (Test-Path $openClawHome) -and -not (Get-AgentExePath 'openclaw')) {
    Write-Host "OpenClaw is not installed (no command or config folder), registration skipped"
} else {
    $openClaw = Get-AgentExePath 'openclaw'
    if (-not $openClaw) {
        # Only the Companion config folder is here; the Gateway runs on the NAS, so there is no local command
        Write-Host "OpenClaw command not found (remote Gateway), registration skipped"
    } else {
        try {
            Register-Mcp 'OpenClaw' $openClaw (@('mcp', 'add', $serverName, '--command', $mcpCommand[0]) + @($mcpCommand[1..($mcpCommand.Count - 1)] | ForEach-Object { '--arg'; $_ }) + @('--no-probe'))
        } catch { $failures += "OpenClaw: $($_.Exception.Message)" }
    }
}

if ($failures) {
    throw ($failures -join '; ')
}
if (-not $script:didWork) {
    Write-Host 'The Playwright MCP server is already registered for the installed agents, skipped'
    $global:SetupStepSkipped = $true
    return
}
Write-Host "Agent MCP setup done (log: $installLog)"
