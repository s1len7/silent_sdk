# Setup the Kilo Code CLI (official @kilocode/cli, npm). Run as admin, after the OpenCode
# step installs Node.js. No account or API key is configured here; run /connect on first use.
# Docs: https://kilo.ai/docs/code-with-ai/platforms/cli
# Telemetry: product telemetry is on by default; experimental.openTelemetry = false
# in ~/.config/kilo/kilo.jsonc turns it off.
# Telemetry: product telemetry is on by default; experimental.openTelemetry = false
# in ~/.config/kilo/kilo.jsonc turns it off.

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

# Prefer the .cmd shim: PowerShell may pick kilo.ps1 first, which the default execution
# policy can block in a new terminal
function Get-KiloPath {
    foreach ($name in 'kilo.cmd', 'kilo.exe', 'kilo') {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    return $null
}

# Create the config folder now; the shared rules are applied by lib-agent-rules.ps1 below
New-Item -ItemType Directory -Force (Join-Path $HOME '.config\kilo') | Out-Null

# kilo.jsonc can hold comments or case-duplicate keys that ConvertFrom-Json
# rejects; then the official environment variable turns telemetry off instead
try {
    $telemetryChanged = Set-JsonConfigValue (Join-Path $HOME '.config\kilo\kilo.jsonc') @{ 'experimental.openTelemetry' = $false }
} catch {
    Write-Warning "Could not edit kilo.jsonc ($($_.Exception.Message)); using KILO_TELEMETRY_LEVEL=off instead"
    $telemetryChanged = Set-UserEnvValue 'KILO_TELEMETRY_LEVEL' 'off'
}

$kiloPath = Get-KiloPath
if ($kiloPath) {
    Write-Host "Kilo Code CLI is already installed, skipped: $kiloPath"
    $rulesChanged = Invoke-AgentRules 'Kilo'
    if (-not $telemetryChanged -and -not $rulesChanged) { $global:SetupStepSkipped = $true }
    return
}

$npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $npm) {
    throw 'npm not found. Run setup-opencode.ps1 first to install Node.js'
}

Write-Host 'Installing the Kilo Code CLI (npm @kilocode/cli)'
$installLog = Join-Path $logDir 'kilo-cli-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & $npm install -g --allow-scripts=@kilocode/cli @kilocode/cli@latest --loglevel error --logs-dir $logDir 2>&1 | Tee-Object -FilePath $installLog
} finally {
    $ErrorActionPreference = $previous
}
if ($LASTEXITCODE -ne 0) { throw "npm install @kilocode/cli failed: exit code $LASTEXITCODE (log: $installLog)" }

$kiloPath = Get-KiloPath
if (-not $kiloPath) { throw "kilo not found after install (npm global bin: $env:APPDATA\npm)" }
$version = ((& $kiloPath --version) -join '').Trim()
if ($LASTEXITCODE -ne 0) { throw "kilo --version failed: exit code $LASTEXITCODE" }
if (-not $version) { throw 'kilo --version returned no version. Reinstall @kilocode/cli' }

Write-Host "Kilo Code CLI $version setup done: $kiloPath"
Write-Host "Update: npm i -g --allow-scripts=@kilocode/cli @kilocode/cli@latest"
Write-Host "Run 'kilo' in a new terminal. Use /connect on first run"
[void](Invoke-AgentRules 'Kilo')
