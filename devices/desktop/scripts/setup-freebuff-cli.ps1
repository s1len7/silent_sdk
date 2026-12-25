# Setup the Freebuff CLI (official freebuff, npm). Run as admin, after the OpenCode
# step installs Node.js. No account is configured here; run freebuff login on first use.
# Docs: https://docs.freebuff.page/cli/
# Telemetry: prompts, usage data and ad signals are collected and there is no
# official opt-out setting, so nothing can be turned off here.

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

# Node.js and the npm global bin in this session too (a fresh install only updates PATH for new processes)
foreach ($dir in "$env:ProgramFiles\nodejs", "$env:APPDATA\npm") {
    if (($env:Path -split ';') -notcontains $dir) { $env:Path = "$dir;$env:Path" }
}

# Prefer the .cmd shim: PowerShell may pick freebuff.ps1 first, which the default execution
# policy can block in a new terminal
function Get-FreebuffPath {
    foreach ($name in 'freebuff.cmd', 'freebuff.exe', 'freebuff') {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    return $null
}

$freebuffPath = Get-FreebuffPath
if ($freebuffPath) {
    Write-LogConsole 'setup-freebuff-cli' "Freebuff CLI is already installed, skipped: $freebuffPath"
    $global:SetupStepSkipped = $true
    return
}

$npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $npm) {
    throw 'npm not found. Run setup-nodejs.ps1 first to install Node.js'
}

Write-LogConsole 'setup-freebuff-cli' 'Installing the Freebuff CLI (npm freebuff)'
$installLog = Join-Path $logDir 'freebuff-cli-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & $npm install -g freebuff@latest --loglevel error --logs-dir $logDir 2>&1 | Tee-Object -FilePath $installLog
} finally {
    $ErrorActionPreference = $previous
}
if ($LASTEXITCODE -ne 0) { throw "npm install freebuff failed: exit code $LASTEXITCODE (log: $installLog)" }

$freebuffPath = Get-FreebuffPath
if (-not $freebuffPath) { throw "freebuff not found after install (npm global bin: $env:APPDATA\npm)" }
$version = ((& $freebuffPath --version) -join '').Trim()
if ($LASTEXITCODE -ne 0) { throw "freebuff --version failed: exit code $LASTEXITCODE" }
if (-not $version) { throw 'freebuff --version returned no version. Reinstall freebuff' }

Write-LogConsole 'setup-freebuff-cli' "Freebuff CLI $version setup done: $freebuffPath"
Write-Host "Update: npm i -g freebuff@latest"
Write-Host "Run 'freebuff login' once, then 'freebuff' in a project folder"
