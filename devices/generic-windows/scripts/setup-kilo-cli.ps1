# Setup the Kilo Code CLI (official @kilocode/cli, npm). Windows common
# script: run setup-nodejs.ps1 first so Node.js/npm exist. No account or
# API key is configured here; the anonymous free models work without login,
# and /connect is only needed for a paid account.
# Docs: https://kilo.ai/docs/code-with-ai/platforms/cli
# Telemetry: product telemetry is on by default; experimental.openTelemetry = false
# in ~/.config/kilo/kilo.jsonc turns it off.

$repoRoot = if ($PSScriptRoot) { (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path } else { $null }

# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($repoRoot) { Join-Path $repoRoot 'tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $repoRoot 'devices\desktop\scripts\lib-agent-rules.ps1')
. (Join-Path $repoRoot 'devices\desktop\scripts\lib-telemetry.ps1')

# Node.js and the npm global bin in this session too (a fresh install only
# updates PATH for new processes). Node.js is machine-wide when installed
# from an admin session and per-user otherwise; cover both locations.
foreach ($dir in "$env:ProgramFiles\nodejs", "$env:LOCALAPPDATA\Programs\nodejs", "$env:APPDATA\npm") {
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

# Check live free models when kilo CLI is installed (no login required for free tier).
$kiloPath = Get-KiloPath
$modelChanged = $false
if ($kiloPath) {
    try {
        $liveFree = @(& $kiloPath models 2>$null | Where-Object { $_ -match 'free' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
        if ($liveFree.Count -gt 0) {
            Write-LogConsole 'setup-kilo-cli' "Detected $($liveFree.Count) free Kilo model(s); top candidate: $($liveFree[0])"
        }
    } catch {
        Write-LogConsole 'setup-kilo-cli' "Skipped live Kilo model lookup: $($_.Exception.Message)"
    }
    Write-LogConsole 'setup-kilo-cli' "Kilo Code CLI is already installed, skipped: $kiloPath"
    $rulesChanged = Invoke-AgentRules 'Kilo'
    if (-not $telemetryChanged -and -not $modelChanged -and -not $rulesChanged) { $global:SetupStepSkipped = $true }
    return
}

$npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $npm) {
    throw 'npm not found. Run setup-nodejs.ps1 first to install Node.js'
}

Write-LogConsole 'setup-kilo-cli' 'Installing the Kilo Code CLI (npm @kilocode/cli)'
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

Write-LogConsole 'setup-kilo-cli' "Kilo Code CLI $version setup done: $kiloPath"
Write-Host "Update: npm i -g --allow-scripts=@kilocode/cli @kilocode/cli@latest"
Write-Host "Run 'kilo' in a new terminal. The free models need no login; use /connect only for a paid account"
[void](Invoke-AgentRules 'Kilo')
