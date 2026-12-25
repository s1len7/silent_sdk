# Setup the Codex CLI (official @openai/codex, npm). Run as admin, after the OpenCode
# step installs Node.js. No account or API key is configured here; sign in on first run.
# Same process as devices/imac-27-2019/scripts/setup_codex_cli.sh: install the CLI and
# link `codex` into the npm global bin (~$env:APPDATA\npm).
# Docs: https://github.com/openai/codex
# Telemetry: usage analytics is on by default; [analytics] enabled = false in
# ~/.codex/config.toml turns it off (official opt-out).
# Defaults: approval_policy = "on-request" and sandbox_mode = "workspace-write"
# (top-level keys), [windows] sandbox = "elevated". Model stays on the Codex
# default. Existing different values are overwritten; reruns skip when all match.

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
. (Join-Path $PSScriptRoot 'lib-agent-rules.ps1')
. (Join-Path $PSScriptRoot 'lib-telemetry.ps1')

# Node.js and the npm global bin in this session too (a fresh install only updates PATH for new processes)
foreach ($dir in "$env:ProgramFiles\nodejs", "$env:APPDATA\npm") {
    if (($env:Path -split ';') -notcontains $dir) { $env:Path = "$dir;$env:Path" }
}

# Prefer the .cmd shim: PowerShell would pick codex.ps1 first, which the default execution
# policy can block in a new terminal
function Get-CodexPath {
    foreach ($name in 'codex.cmd', 'codex.exe', 'codex') {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    return $null
}


# Set a top-level (section-less) key in config.toml, before the first [section].
function Set-CodexTopLevelValue {
    param([string]$Path, [string]$Key, [string]$Value)
    $lines = @()
    if (Test-Path $Path) { $lines = @([IO.File]::ReadAllLines($Path)) }
    $newLine = "$Key = $Value"
    $keyIndex = -1
    $firstSection = $lines.Count
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match '^\s*\[') { $firstSection = $i; break }
        if ($lines[$i] -match "^\s*$Key\s*=") { $keyIndex = $i }
    }
    if ($keyIndex -ge 0 -and $lines[$keyIndex].Trim() -eq $newLine) { return $false }
    if ($keyIndex -ge 0) {
        $lines[$keyIndex] = $newLine
    } elseif ($firstSection -eq 0) {
        $lines = @($newLine) + $lines
    } else {
        $lines = @($lines[0..($firstSection - 1)]) + $newLine + @($lines[$firstSection..($lines.Count - 1)])
    }
    New-Item -ItemType Directory -Force (Split-Path $Path) | Out-Null
    [IO.File]::WriteAllText($Path, (($lines -join "`n") + "`n"), (New-Object Text.UTF8Encoding($false)))
    Write-LogConsole 'setup-codex-cli' "Codex default set: $newLine in $Path"
    return $true
}

function Set-CodexDefaults {
    $config = Join-Path $HOME '.codex\config.toml'
    $changed = $false
    if (Set-CodexTopLevelValue $config 'approval_policy' '"on-request"') { $changed = $true }
    if (Set-CodexTopLevelValue $config 'sandbox_mode' '"workspace-write"') { $changed = $true }
    if (Set-TomlConfigValue $config 'windows' 'sandbox' '"elevated"') { $changed = $true }
    return $changed
}

$telemetryChanged = Set-TomlConfigValue (Join-Path $HOME '.codex\config.toml') 'analytics' 'enabled' 'false'
$defaultsChanged = Set-CodexDefaults

$codexPath = Get-CodexPath
if ($codexPath) {
    Write-LogConsole 'setup-codex-cli' "Codex CLI is already installed, skipped: $codexPath"
    $rulesChanged = Invoke-AgentRules 'Codex'
    if (-not $telemetryChanged -and -not $defaultsChanged -and -not $rulesChanged) { $global:SetupStepSkipped = $true }
    return
}

$npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $npm) {
    throw 'npm not found. Run setup-nodejs.ps1 first to install Node.js'
}

Write-LogConsole 'setup-codex-cli' 'Installing the Codex CLI (npm @openai/codex)'
$installLog = Join-Path $logDir 'codex-cli-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & $npm install -g @openai/codex@latest --loglevel error 2>&1 | Tee-Object -FilePath $installLog
} finally {
    $ErrorActionPreference = $previous
}
if ($LASTEXITCODE -ne 0) { throw "npm install @openai/codex failed: exit code $LASTEXITCODE (log: $installLog)" }

$codexPath = Get-CodexPath
if (-not $codexPath) { throw "codex not found after install (npm global bin: $env:APPDATA\npm)" }
$version = ((& $codexPath --version) -join '').Trim()
if ($LASTEXITCODE -ne 0) { throw "codex --version failed: exit code $LASTEXITCODE" }
if (-not $version) { throw 'codex --version returned no version. Reinstall @openai/codex' }

Write-LogConsole 'setup-codex-cli' "Codex CLI $version setup done: $codexPath"
Write-Host "Update: npm i -g @openai/codex@latest"
Write-Host "Run 'codex' in a new terminal (sign in with your OpenAI account on first run)"
[void](Invoke-AgentRules 'Codex')
