# MCP 서버 등록 공통 함수. setup-*-mcp.ps1 모듈이 쓴다.
# 사용 전 $serverName, $mcpCommand, $script:McpModule, $script:didWork를 정하고
# 환경 변수가 필요하면 $mcpEnv 해시테이블도 정한다 (없으면 환경 변수 없이 등록).
# lib-agent-detect.ps1과 lib-addon.ps1을 먼저 불러온다.

# True when the server is registered; with $mcpEnv set, the config file must also carry every env key
function Test-McpListed {
    param([string]$File, [string]$ConfigPath)
    # OpenCode, Gemini CLI and Kilo list commands do not reliably show user-scope servers
    # (untrusted folder suppression, background service), so their config file is checked
    if ($ConfigPath) {
        if (-not (Test-Path $ConfigPath)) { return $false }
        $text = [IO.File]::ReadAllText($ConfigPath)
        # JSON configs quote the name; TOML (Codex) writes it bare in a table header
        $named = ($text.IndexOf(('"' + $serverName + '"'), [StringComparison]::Ordinal) -ge 0) -or
                 ($text.IndexOf(('.' + $serverName + ']'), [StringComparison]::Ordinal) -ge 0) -or
                 ($text.IndexOf(('.' + $serverName + '.'), [StringComparison]::Ordinal) -ge 0)
        if (-not $named) { return $false }
        # A registration made without the env (manual add, older module) does not count:
        # the env carries settings such as telemetry off, so it must be present too
        if ($mcpEnv) {
            foreach ($key in $mcpEnv.Keys) {
                if ($text.IndexOf($key, [StringComparison]::Ordinal) -lt 0) { return $false }
            }
        }
        return $true
    }
    $result = Invoke-Captured $File @('mcp', 'list')
    $text = "$($result.Out)`n$($result.Err)"
    return ($text.IndexOf($serverName, [StringComparison]::Ordinal) -ge 0)
}

# Register the server with one agent through its mcp add command, then check the list
function Register-Mcp {
    param([string]$Label, [string]$File, [string[]]$Arguments, [string]$ConfigPath, [string[]]$RemoveArguments)
    if (Test-McpListed $File $ConfigPath) {
        Write-LogConsole $script:McpModule "$Label`: $serverName MCP is already registered"
        return
    }
    if ($RemoveArguments) {
        # An earlier registration without the env keys blocks mcp add; remove it first.
        # Failure here is fine when nothing was registered yet.
        Invoke-Logged $File $RemoveArguments | Out-Null
    }
    $code = Invoke-Logged $File $Arguments
    Assert-ExitCode $code "$Label mcp add"
    if (-not (Test-McpListed $File $ConfigPath)) { throw "$serverName was not listed after adding it" }
    $script:didWork = $true
    Write-LogConsole $script:McpModule "$Label`: registered the $serverName MCP server"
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
const [configPath, schema, name, ...rest] = process.argv.slice(2);
const envAt = rest.indexOf('--env');
const command = envAt >= 0 ? rest.slice(0, envAt) : rest;
const envPairs = envAt >= 0 ? rest.slice(envAt + 1) : [];
let config = { $schema: schema };
if (fs.existsSync(configPath) && fs.readFileSync(configPath, 'utf8').trim()) {
  try { config = JSON.parse(fs.readFileSync(configPath, 'utf8')); }
  catch (e) { console.error('Invalid JSON in ' + configPath + ': ' + e.message); process.exit(1); }
}
config.mcp = config.mcp || {};
const entry = { type: 'local', command, enabled: true };
if (envPairs.length) {
  entry.environment = {};
  for (const pair of envPairs) {
    const eq = pair.indexOf('=');
    entry.environment[pair.slice(0, eq)] = pair.slice(eq + 1);
  }
}
config.mcp[name] = entry;
fs.writeFileSync(configPath, JSON.stringify(config, null, 2) + String.fromCharCode(10));
'@
    [IO.File]::WriteAllText($scriptFile, $js, (New-Object Text.UTF8Encoding($false)))
    try {
        $envArgs = @()
    if ($mcpEnv) { $envArgs = @('--env') + @($mcpEnv.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) }
    $code = Invoke-Logged $node (@($scriptFile, $ConfigPath, $Schema, $serverName) + $mcpCommand + $envArgs)
        Assert-ExitCode $code 'config update'
    } finally {
        Remove-Item $scriptFile -Force -ErrorAction SilentlyContinue
    }
}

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
    if ($mcpEnv) { $entry | Add-Member -NotePropertyName env -NotePropertyValue ([pscustomobject]$mcpEnv) }
    $servers | Add-Member -NotePropertyName $serverName -NotePropertyValue $entry -Force
    $config | Add-Member -NotePropertyName mcpServers -NotePropertyValue $servers -Force
    New-Item -ItemType Directory -Force (Split-Path $ConfigPath) | Out-Null
    [IO.File]::WriteAllText($ConfigPath, ($config | ConvertTo-Json -Depth 20), (New-Object Text.UTF8Encoding($false)))
}
