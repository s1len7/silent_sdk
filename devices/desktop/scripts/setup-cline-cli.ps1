# Setup the Cline CLI (official cline, npm). Run as admin, after the OpenCode
# step installs Node.js. No account or API key is configured here; connect a provider on first run.
# Docs: https://cline.bot
# Telemetry: error and usage reporting is on by default; telemetryOptOut = true
# in ~/.cline/data/settings/global-settings.json turns it off.
# Telemetry: error and usage reporting is on by default; telemetryOptOut = true
# in ~/.cline/data/settings/global-settings.json turns it off.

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

# Prefer the .cmd shim: PowerShell may pick cline.ps1 first, which the default execution
# policy can block in a new terminal
function Get-ClinePath {
    foreach ($name in 'cline.cmd', 'cline.exe', 'cline') {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    return $null
}

# Create the config folder now; the shared rules are applied by lib-agent-rules.ps1 below
New-Item -ItemType Directory -Force (Join-Path $HOME '.cline') | Out-Null

$telemetryChanged = Set-JsonConfigValue (Join-Path $HOME '.cline\data\settings\global-settings.json') @{ 'telemetryOptOut' = $true }
if ($telemetryChanged) { Write-Host 'Restart Cline (or run cline hub stop) for the telemetry opt-out to take effect' }

# Default to the free model; only when already signed in.
$modelChanged = $false
$providersPath = Join-Path $HOME '.cline\data\settings\providers.json'
if (Test-Path $providersPath) {
    $providers = [IO.File]::ReadAllText($providersPath) | ConvertFrom-Json
    if ($providers.providers.cline.settings) {
        $modelChanged = Set-JsonConfigValue $providersPath @{
            'lastUsedProvider' = 'cline'
            'providers.cline.settings.model' = 'cline-free/nemotron-3.5-super-vl'
        }
    }
}

# A stale hub daemon (running over a day) makes even --help hang; stop it.
$hubKilled = $false
Get-CimInstance Win32_Process -Filter "Name='cline.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like '*--cline-hub-daemon*' -and $_.CreationDate -lt (Get-Date).AddDays(-1) } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; $script:hubKilled = $true }
if ($hubKilled) { Write-Host 'Stopped stale Cline hub daemon (over 1 day old)' }

$clinePath = Get-ClinePath
if ($clinePath) {
    Write-LogConsole 'setup-cline-cli' "Cline CLI is already installed, skipped: $clinePath"
    $rulesChanged = Invoke-AgentRules 'Cline CLI'
    if (-not $telemetryChanged -and -not $modelChanged -and -not $hubKilled -and -not $rulesChanged) { $global:SetupStepSkipped = $true }
    return
}

$npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $npm) {
    throw 'npm not found. Run setup-nodejs.ps1 first to install Node.js'
}

Write-LogConsole 'setup-cline-cli' 'Installing the Cline CLI (npm cline)'
$installLog = Join-Path $logDir 'cline-cli-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & $npm install -g --allow-scripts=cline cline@latest --loglevel error --logs-dir $logDir 2>&1 | Tee-Object -FilePath $installLog
} finally {
    $ErrorActionPreference = $previous
}
if ($LASTEXITCODE -ne 0) { throw "npm install cline failed: exit code $LASTEXITCODE (log: $installLog)" }

$clinePath = Get-ClinePath
if (-not $clinePath) { throw "cline not found after install (npm global bin: $env:APPDATA\npm)" }
$version = ((& $clinePath --version) -join '').Trim()
if ($LASTEXITCODE -ne 0) { throw "cline --version failed: exit code $LASTEXITCODE" }
if (-not $version) { throw 'cline --version returned no version. Reinstall cline' }

Write-LogConsole 'setup-cline-cli' "Cline CLI $version setup done: $clinePath"
Write-Host "Update: npm i -g --allow-scripts=cline cline@latest"
Write-Host "Run 'cline' in a new terminal"
[void](Invoke-AgentRules 'Cline CLI')
