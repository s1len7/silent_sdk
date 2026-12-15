# Setup REA (Reverse Engineer Anything, npm rea-agents): install the rea command, then
# register its MCP server and bundled workflow skill with every detected agent.
# Run as admin, after the agents and Node.js are installed. Hopper (deep native
# analysis) is not installed here; JS/Electron and .NET analysis work without it.
# Docs: https://github.com/morluto/rea

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null

# Node.js and the npm global bin in this session too (a fresh install only updates PATH for new processes)
foreach ($dir in "$env:ProgramFiles\nodejs", "$env:LOCALAPPDATA\Programs\nodejs", "$env:APPDATA\npm") {
    if ((Test-Path $dir) -and (($env:Path -split ';') -notcontains $dir)) { $env:Path = "$dir;$env:Path" }
}

# Prefer the .cmd shim: PowerShell may pick rea.ps1 first, which the default execution
# policy can block in a new terminal
function Get-ReaPath {
    foreach ($name in 'rea.cmd', 'rea.exe', 'rea') {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    return $null
}

function Invoke-Logged {
    param([string]$File, [string[]]$Arguments, [string]$LogFile)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $File @Arguments 2>&1 | ForEach-Object {
            Write-Host $_
            $_ | Out-File -FilePath $LogFile -Append -Encoding utf8
        }
        return $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previous
    }
}

$reaPath = Get-ReaPath
if (-not $reaPath) {
    $npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
    if (-not $npm) {
        throw 'npm not found. Run setup-opencode.ps1 first to install Node.js'
    }
    Write-Host 'Installing REA (npm rea-agents)'
    $installLog = Join-Path $logDir 'rea-install.log'
    $code = Invoke-Logged $npm @('install', '-g', 'rea-agents@latest', '--loglevel', 'error', '--logs-dir', $logDir) $installLog
    if ($code -ne 0) { throw "npm install rea-agents failed: exit code $code (log: $installLog)" }
    $reaPath = Get-ReaPath
    if (-not $reaPath) { throw "rea not found after install (npm global bin: $env:APPDATA\npm)" }
}

$version = ((& $reaPath --version) -join '').Trim()
if ($LASTEXITCODE -ne 0) { throw "rea --version failed: exit code $LASTEXITCODE" }
if (-not $version) { throw 'rea --version returned no version. Reinstall rea-agents' }

# Register the MCP server and skill with every detected agent. Rerunning is safe:
# REA backs up existing config and keeps the registration pinned to this version.
Write-Host "Registering the REA MCP server with the detected agents (REA $version)"
$setupLog = Join-Path $logDir 'rea-setup.log'
$code = Invoke-Logged $reaPath @('setup', '--yes', '--all-detected') $setupLog
if ($code -ne 0) { throw "rea setup failed: exit code $code (log: $setupLog)" }

Write-Host "REA $version setup done: $reaPath"
Write-Host "Update: rea update, then rerun this step to refresh the registrations"
Write-Host "Restart the agents to load the REA MCP server"
