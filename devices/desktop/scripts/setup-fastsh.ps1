# Setup fastsh (https://github.com/QwinkleTee/fastsh): download the latest
# Windows release, verify it against SHA256SUMS.txt, then register its MCP
# server (run, run_batch, session) with the detected agents only.
# Plain `install` registers MCP configs only; --with-rules (usage rules and
# PreToolUse hooks) is intentionally not used, it overlaps agent-rules.
# Telemetry: none outbound in source; metrics stay in a local ledger and the
# dashboard binds 127.0.0.1 only. Run after the agents are installed.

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

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }

# fastsh client id -> agent command name for executable detection
$targets = [ordered]@{
    'claude-code' = 'claude'
    'antigravity' = 'agy'
    'codex'       = 'codex'
    'opencode'    = 'opencode'
    'hermes'      = 'hermes'
    'cursor'      = 'cursor'
    'copilot-cli' = 'copilot'
    'openclaw'    = 'openclaw'
}
$only = @()
foreach ($id in $targets.Keys) {
    if (Get-AgentExePath $targets[$id]) { $only += $id }
    else { [void](Write-AgentSkipWarning $id $targets[$id]) }
}
if ($only.Count -eq 0) { throw 'No supported agent found, fastsh registration skipped' }

$installedExe = Join-Path $env:LOCALAPPDATA 'fastsh\fastsh.exe'
$releaseBase = 'https://github.com/QwinkleTee/fastsh/releases/latest/download'

# Where fastsh writes its MCP entry per client (fastsh docs/AGENT_SETUP.md,
# manual config locations). A detected client without a fastsh entry still
# needs registration; when everything is installed and registered the step skips
# without downloading anything.
$xdgConfig = if ($env:XDG_CONFIG_HOME) { $env:XDG_CONFIG_HOME } else { "$env:USERPROFILE\.config" }
$claudeDir = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { $env:USERPROFILE }
$codexDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { "$env:USERPROFILE\.codex" }
$hermesHome = if ($env:HERMES_HOME) { $env:HERMES_HOME } else { Join-Path $env:LOCALAPPDATA 'hermes' }
$copilotHome = if ($env:COPILOT_HOME) { $env:COPILOT_HOME } else { "$env:USERPROFILE\.copilot" }
$openClawConfig = if ($env:OPENCLAW_CONFIG_PATH) { $env:OPENCLAW_CONFIG_PATH } elseif ($env:OPENCLAW_STATE_DIR) { Join-Path $env:OPENCLAW_STATE_DIR 'openclaw.json' } else { "$env:USERPROFILE\.openclaw\openclaw.json" }
$fastshJson = '"fastsh"\s*:'
$fastshConfigs = @{
    'claude-code' = @{ Configs = @((Join-Path $claudeDir '.claude.json')); Pattern = $fastshJson }
    'antigravity' = @{ Configs = @("$env:USERPROFILE\.gemini\config\mcp_config.json", "$env:USERPROFILE\.gemini\antigravity\mcp_config.json"); Pattern = $fastshJson }
    'codex'       = @{ Configs = @((Join-Path $codexDir 'config.toml')); Pattern = '(?m)^\s*\[mcp_servers\.fastsh(\]|\.)' }
    'opencode'    = @{ Configs = @((Join-Path $xdgConfig 'opencode\opencode.json'), (Join-Path $xdgConfig 'opencode\opencode.jsonc')); Pattern = $fastshJson }
    'hermes'      = @{ Configs = @((Join-Path $hermesHome 'config.yaml')); Pattern = '(?m)^\s+fastsh:\s*$' }
    'cursor'      = @{ Configs = @("$env:USERPROFILE\.cursor\mcp.json", '.cursor\mcp.json'); Pattern = $fastshJson }
    'copilot-cli' = @{ Configs = @((Join-Path $copilotHome 'mcp-config.json')); Pattern = $fastshJson }
    'openclaw'    = @{ Configs = @($openClawConfig); Pattern = $fastshJson }
}
$missingClients = @()
foreach ($id in $only) {
    $registered = $false
    foreach ($configPath in $fastshConfigs[$id].Configs) {
        if ((Test-Path -LiteralPath $configPath) -and ([IO.File]::ReadAllText($configPath) -match $fastshConfigs[$id].Pattern)) { $registered = $true; break }
    }
    if (-not $registered) { $missingClients += $id }
}

$installedVersion = $null
if (Test-Path -LiteralPath $installedExe) {
    $installedVersion = ((& $installedExe --version) -join '').Trim()
    if ($LASTEXITCODE -ne 0) { $installedVersion = $null }
}
if ($installedVersion -and $missingClients.Count -eq 0) {
    Write-LogConsole 'setup-fastsh' "fastsh $installedVersion is already installed and registered, skipped"
    $global:SetupStepSkipped = $true
    return
}

$tmpDir = Join-Path $env:TEMP 'fastsh-setup'
New-Item -ItemType Directory -Force $tmpDir | Out-Null
$exePath = Join-Path $tmpDir 'fastsh-windows-x86_64.exe'
$sumsPath = Join-Path $tmpDir 'SHA256SUMS.txt'

Write-LogConsole 'setup-fastsh' 'Downloading fastsh (latest release)'
Write-LogConsole 'setup-fastsh' "Downloading $(Split-Path $exePath -Leaf)"
& curl.exe -fL --progress-bar -o $exePath "$releaseBase/fastsh-windows-x86_64.exe"
if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }
Invoke-WebRequest "$releaseBase/SHA256SUMS.txt" -OutFile $sumsPath -UseBasicParsing -TimeoutSec 30

$expected = $null
foreach ($line in Get-Content $sumsPath) {
    if ($line -match '^([0-9a-fA-F]{64})\s+\*?fastsh-windows-x86_64\.exe$') { $expected = $Matches[1].ToLower() }
}
if (-not $expected) { throw 'fastsh-windows-x86_64.exe entry not found in SHA256SUMS.txt' }
$actual = (Get-FileHash $exePath -Algorithm SHA256).Hash.ToLower()
if ($actual -ne $expected) { throw "SHA256 mismatch: expected $expected, got $actual" }
Write-LogConsole 'setup-fastsh' 'SHA256 verified'

if ((Test-Path $installedExe) -and ((Get-FileHash $installedExe -Algorithm SHA256).Hash.ToLower() -eq $actual)) {
    Write-LogConsole 'setup-fastsh' "fastsh binary already installed: $installedExe"
}

Write-LogConsole 'setup-fastsh' "Registering fastsh MCP with: $($only -join ', ')"
New-Item -ItemType Directory -Force $logDir | Out-Null
$setupLog = Join-Path $logDir 'fastsh-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & $exePath install --only ($only -join ',') 2>&1 | ForEach-Object {
        Write-Host $_
        $_ | Out-File -FilePath $setupLog -Append -Encoding utf8
    }
    $code = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $previous
}
if ($code -ne 0) { throw "fastsh install failed: exit code $code (log: $setupLog)" }
if (-not (Test-Path $installedExe)) { throw "fastsh.exe not found after install: $installedExe" }

$version = ((& $installedExe --version) -join '').Trim()
Write-LogConsole 'setup-fastsh' "fastsh setup done: $version ($installedExe)"
Write-Host 'Restart the agents to load the fastsh MCP server'
