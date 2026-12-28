# Setup the Vaaya CLI (official vaaya-cli, npm). Run after setup-nodejs.ps1 installs Node.js.
# Installs ONLY the `vaaya` terminal command (does NOT modify other agents' MCP/CLAUDE.md configs).
# No account or API key is configured here; sign in or set VAAYA_FREELLM_API_KEY on first use.
# Docs: https://www.npmjs.com/package/vaaya-cli
# WARNING: Vaaya's default 'auto' mode bills the paid wallet unless VAAYA_FREELLM_API_KEY
# (free 200k tokens/day tier) is configured. Always verify active key/tier before running tasks.
# Free LLM API (200k tokens/day, reset 00:00 IST / 03:30 KST, no training): https://vaaya.ai/free-llm-api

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

# Include Node.js and npm global bin in this session (fresh installs only update PATH for new processes)
foreach ($dir in "$env:ProgramFiles\nodejs", "$env:APPDATA\npm") {
    if (($env:Path -split ';') -notcontains $dir) { $env:Path = "$dir;$env:Path" }
}

# Prefer the .cmd shim: PowerShell may pick vaaya.ps1 first, which execution policy can block
function Get-VaayaPath {
    foreach ($name in 'vaaya.cmd', 'vaaya.exe', 'vaaya') {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    return $null
}

$vaayaPath = Get-VaayaPath
if ($vaayaPath) {
    Write-LogConsole 'setup-vaaya-cli' "Vaaya CLI is already installed, skipped: $vaayaPath"
    Write-LogConsole 'setup-vaaya-cli' 'WARNING: default auto mode uses paid wallet unless VAAYA_FREELLM_API_KEY (free tier) is set'
    $global:SetupStepSkipped = $true
    return
}

$npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $npm) {
    throw 'npm not found. Run setup-nodejs.ps1 first to install Node.js'
}

Write-LogConsole 'setup-vaaya-cli' 'Installing the Vaaya CLI (npm vaaya-cli@latest)'
$installLog = Join-Path $logDir 'vaaya-cli-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & $npm install -g vaaya-cli@latest --loglevel error --logs-dir $logDir 2>&1 | Tee-Object -FilePath $installLog
} finally {
    $ErrorActionPreference = $previous
}
if ($LASTEXITCODE -ne 0) { throw "npm install vaaya-cli failed: exit code $LASTEXITCODE (log: $installLog)" }

$vaayaPath = Get-VaayaPath
if (-not $vaayaPath) { throw "vaaya not found after install (npm global bin: $env:APPDATA\npm)" }
$version = ((& $vaayaPath --version) -join '').Trim()
if ($LASTEXITCODE -ne 0) { throw "vaaya --version failed: exit code $LASTEXITCODE" }
if (-not $version) { throw 'vaaya --version returned no version. Reinstall vaaya-cli' }

Write-LogConsole 'setup-vaaya-cli' "Vaaya CLI $version setup done: $vaayaPath"
Write-LogConsole 'setup-vaaya-cli' 'WARNING: default auto mode uses paid wallet unless VAAYA_FREELLM_API_KEY (free tier) is set'
Write-Host "Update: npm i -g vaaya-cli@latest"
Write-Host "First run: 'vaaya status' or set VAAYA_FREELLM_API_KEY (free key: https://vaaya.ai/free-llm-api/key)"
