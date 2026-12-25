# Setup the Gemini CLI (official @google/gemini-cli, npm). Run as admin, after the OpenCode
# step installs Node.js. No account or API key is configured here; sign in on first run.
# Docs: https://github.com/google-gemini/gemini-cli
# Telemetry: anonymous usage statistics are on by default;
# privacy.usageStatisticsEnabled = false in ~/.gemini/settings.json turns them off.
# Telemetry: anonymous usage statistics are on by default;
# privacy.usageStatisticsEnabled = false in ~/.gemini/settings.json turns them off.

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

# Prefer the .cmd shim: PowerShell may pick gemini.ps1 first, which the default execution
# policy can block in a new terminal
function Get-GeminiPath {
    foreach ($name in 'gemini.cmd', 'gemini.exe', 'gemini') {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    return $null
}

# Create the config folder now; the shared rules are applied by lib-agent-rules.ps1 below
New-Item -ItemType Directory -Force (Join-Path $HOME '.gemini') | Out-Null

$telemetryChanged = Set-JsonConfigValue (Join-Path $HOME '.gemini\settings.json') @{ 'privacy.usageStatisticsEnabled' = $false }

$geminiPath = Get-GeminiPath
if ($geminiPath) {
    Write-LogConsole 'setup-gemini-cli' "Gemini CLI is already installed, skipped: $geminiPath"
    $rulesChanged = Invoke-AgentRules 'Gemini CLI'
    if (-not $telemetryChanged -and -not $rulesChanged) { $global:SetupStepSkipped = $true }
    return
}

$npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $npm) {
    throw 'npm not found. Run setup-nodejs.ps1 first to install Node.js'
}

Write-LogConsole 'setup-gemini-cli' 'Installing the Gemini CLI (npm @google/gemini-cli)'
$installLog = Join-Path $logDir 'gemini-cli-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & $npm install -g --allow-scripts=@google/gemini-cli @google/gemini-cli@latest --loglevel error --logs-dir $logDir 2>&1 | Tee-Object -FilePath $installLog
} finally {
    $ErrorActionPreference = $previous
}
if ($LASTEXITCODE -ne 0) { throw "npm install @google/gemini-cli failed: exit code $LASTEXITCODE (log: $installLog)" }

$geminiPath = Get-GeminiPath
if (-not $geminiPath) { throw "gemini not found after install (npm global bin: $env:APPDATA\npm)" }
$version = ((& $geminiPath --version) -join '').Trim()
if ($LASTEXITCODE -ne 0) { throw "gemini --version failed: exit code $LASTEXITCODE" }
if (-not $version) { throw 'gemini --version returned no version. Reinstall @google/gemini-cli' }

Write-LogConsole 'setup-gemini-cli' "Gemini CLI $version setup done: $geminiPath"
Write-Host "Update: npm i -g --allow-scripts=@google/gemini-cli @google/gemini-cli@latest"
Write-Host "Run 'gemini' in a new terminal"
[void](Invoke-AgentRules 'Gemini CLI')
