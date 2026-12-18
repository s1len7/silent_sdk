# Register the Chrome DevTools MCP server (chrome-devtools) with the AI agents on this PC.
# Claude Code gets the official plugin (the MCP server plus its debugging and performance
# skills); OpenCode, Codex, Gemini CLI and OpenClaw use their own mcp add commands; Kilo only
# has an interactive mcp add, so its config file gets the entry directly. Devin CLI gets the
# entry in %APPDATA%\devin\mcp_config.json directly.
# The server runs as npx -y chrome-devtools-mcp@latest --no-usage-statistics
# --no-performance-crux and starts its own Chrome when a tool is first used, so
# Node.js and Google Chrome must be installed.
# Telemetry: usage statistics and CrUX URL lookups are on by default. The flags
# above cover direct registrations; the global config file
# (%LOCALAPPDATA%\Google\cd4a\config.json) also covers the Claude Code plugin,
# which cannot pass arguments.
# Docs: https://github.com/ChromeDevTools/chrome-devtools-mcp

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-agent-detect.ps1')
$installLog = Join-Path $logDir 'chrome-devtools-mcp-install.log'
$env:DISABLE_TELEMETRY = '1'
. (Join-Path $PSScriptRoot 'lib-telemetry.ps1')

# Node.js and the npm global bin in this session too (a fresh install only updates PATH for new processes)
foreach ($dir in "$env:ProgramFiles\nodejs", "$env:LOCALAPPDATA\Programs\nodejs", "$env:APPDATA\npm") {
    if ((Test-Path $dir) -and (($env:Path -split ';') -notcontains $dir)) { $env:Path = "$dir;$env:Path" }
}

$serverName = 'chrome-devtools'
$mcpCommand = @('npx', '-y', 'chrome-devtools-mcp@latest', '--no-usage-statistics', '--no-performance-crux')
$claudePlugin = 'chrome-devtools-mcp@chrome-devtools-plugins'
$claudeMarketplace = 'ChromeDevTools/chrome-devtools-mcp'
$kiloConfig = "$HOME\.config\kilo\kilo.jsonc"

$script:didWork = $false
$failures = @()

# Global config: usage statistics and CrUX lookups off for every launch path,
# including the Claude Code plugin
$cd4aConfig = Join-Path $env:LOCALAPPDATA 'Google\cd4a\config.json'
if (Set-JsonConfigValue $cd4aConfig @{ 'usageStatistics' = $false; 'performanceCrux' = $false }) {
    $script:didWork = $true
}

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
    if ($ConfigPath) {
        return ((Test-Path $ConfigPath) -and ([IO.File]::ReadAllText($ConfigPath).IndexOf(('"' + $serverName + '"'), [StringComparison]::Ordinal) -ge 0))
    }
    $result = Invoke-Captured $File @('mcp', 'list')
    $text = "$($result.Out)`n$($result.Err)"
    return ($text.IndexOf($serverName, [StringComparison]::Ordinal) -ge 0)
}

# Register the server with one agent through its mcp add command, then check the list
function Register-Mcp {
    param([string]$Label, [string]$File, [string[]]$Arguments)
    if (Test-McpListed $File) {
        Write-Host "$Label`: $serverName MCP is already registered"
        return
    }
    $code = Invoke-Logged $File $Arguments
    Assert-ExitCode $code "$Label mcp add"
    if (-not (Test-McpListed $File)) { throw "$serverName was not listed after adding it" }
    $script:didWork = $true
    Write-Host "$Label`: registered the $serverName MCP server"
}

function Get-ClaudePluginId {
    param([string]$Claude)
    $result = Invoke-Captured $Claude @('plugin', 'list', '--json')
    if ($result.Code -ne 0) { throw "claude plugin list failed: $($result.Err.Trim())" }
    $text = $result.Out.Trim()
    if (-not $text) { return @() }
    try {
        $items = $text | ConvertFrom-Json
        @($items | ForEach-Object { "$($_.id)" })
    } catch {
        throw "Could not parse claude plugin list --json: $($_.Exception.Message)"
    }
}

function Install-ClaudePlugin {
    param([string]$Claude)
    if (@(Get-ClaudePluginId $Claude) -contains $claudePlugin) {
        Write-Host "Claude Code: plugin $claudePlugin is already installed"
        return
    }
    $code = Invoke-Logged $Claude @('plugin', 'marketplace', 'add', $claudeMarketplace)
    Assert-ExitCode $code "claude plugin marketplace add $claudeMarketplace"
    # -y is needed because setup runs without a TTY when a plugin declares an install command
    $code = Invoke-Logged $Claude @('plugin', 'install', $claudePlugin, '-y')
    Assert-ExitCode $code "claude plugin install $claudePlugin"
    if (-not (@(Get-ClaudePluginId $Claude) -contains $claudePlugin)) {
        throw "plugin $claudePlugin was not listed after install"
    }
    $script:didWork = $true
    Write-Host "Claude Code: installed plugin $claudePlugin"
}

# Kilo and OpenCode only offer an interactive mcp add, so the entry is written into the config file
function Add-ConfigEntry {
    param([string]$ConfigPath, [string]$Schema)
    $config = $null
    if (Test-Path $ConfigPath) {
        $text = [IO.File]::ReadAllText($ConfigPath)
        if ($text.Trim()) {
            try { $config = $text | ConvertFrom-Json }
            catch { throw "Invalid JSON in ${ConfigPath} (comments are not supported). Add the $serverName entry by hand" }
        }
    }
    if (-not $config) { $config = [pscustomobject]@{ '$schema' = $Schema } }
    $entry = [pscustomobject]@{ type = 'local'; command = $mcpCommand; enabled = $true }
    $mcp = if ($config.mcp) { $config.mcp } else { [pscustomobject]@{} }
    $mcp | Add-Member -NotePropertyName $serverName -NotePropertyValue $entry -Force
    $config | Add-Member -NotePropertyName mcp -NotePropertyValue $mcp -Force
    New-Item -ItemType Directory -Force (Split-Path $ConfigPath) | Out-Null
    [IO.File]::WriteAllText($ConfigPath, ($config | ConvertTo-Json -Depth 20), (New-Object Text.UTF8Encoding($false)))
}

$npx = Get-CommandPath 'npx'
if (-not $npx) { throw 'npx not found. Run setup-nodejs.ps1 first to install Node.js' }
$chromeCandidates = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
)
if (-not ($chromeCandidates | Where-Object { Test-Path $_ })) {
    throw 'Google Chrome not found. Run setup-chrome.ps1 first'
}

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

# Claude Code: official plugin, which also brings the Chrome DevTools skills
$claudeHome = "$HOME\.claude"
if (-not (Test-Path $claudeHome) -and -not (Get-AgentExePath 'claude')) {
    Write-Host "Claude Code is not installed (no command or config folder), registration skipped"
} else {
    $claude = Get-AgentExePath 'claude'
    if (-not $claude) {
        $failures += 'Claude Code: claude command not found. Run the Claude Code setup step first'
    } else {
        try { Install-ClaudePlugin $claude }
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
        try { Register-Mcp 'Gemini CLI' $gemini (@('mcp', 'add', '-s', 'user', $serverName) + $mcpCommand) }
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
    } elseif (Test-McpListed $kilo) {
        Write-Host "Kilo: $serverName MCP is already registered"
    } else {
        try {
            Add-ConfigEntry $kiloConfig 'https://app.kilo.ai/config.json'
            if (-not (Test-McpListed $kilo)) { throw "$serverName was not listed after adding it" }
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
            Register-Mcp 'OpenClaw' $openClaw @(
                'mcp', 'add', $serverName,
                '--command', 'npx', '--arg', '-y', '--arg', 'chrome-devtools-mcp@latest',
                '--arg', '--no-usage-statistics', '--arg', '--no-performance-crux', '--no-probe'
            )
        } catch { $failures += "OpenClaw: $($_.Exception.Message)" }
    }
}

if ($failures) {
    throw ($failures -join '; ')
}
if (-not $script:didWork) {
    Write-Host 'The Chrome DevTools MCP server is already registered for the installed agents, skipped'
    $global:SetupStepSkipped = $true
    return
}
Write-Host "Agent MCP setup done (log: $installLog)"
