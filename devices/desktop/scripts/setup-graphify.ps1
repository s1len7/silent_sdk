# Setup graphify (PyPI graphifyy, uv tool): install the graphify command, then
# register its skill with every detected agent. Run as admin, after the agents
# are installed. Code extraction is local; no LLM or API key is needed for
# graphify update.
# Docs: https://github.com/Graphify-Labs/graphify
# Telemetry: none (no tracking or analytics). The local query log
# (~/.cache/graphify-queries.log) is turned off with the
# GRAPHIFY_QUERY_LOG_DISABLE user environment variable.

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-agent-detect.ps1')
. (Join-Path $PSScriptRoot 'lib-telemetry.ps1')
[void](Set-UserEnvValue 'GRAPHIFY_QUERY_LOG_DISABLE' '1')

# uv tool installs commands into ~/.local/bin and winget links uv into
# WinGet\Links; a fresh install only updates PATH for new processes
foreach ($dir in "$env:USERPROFILE\.local\bin", "$env:LOCALAPPDATA\Microsoft\WinGet\Links") {
    if ((Test-Path $dir) -and (($env:Path -split ';') -notcontains $dir)) { $env:Path = "$dir;$env:Path" }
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

$graphifyPath = (Get-Command graphify.exe -ErrorAction SilentlyContinue).Source
if (-not $graphifyPath) {
    $uv = (Get-Command uv.exe -ErrorAction SilentlyContinue).Source
    if (-not $uv) {
        # uv is not installed by another step yet, so install it here (winget)
        $winget = "$env:LOCALAPPDATA\Microsoft\WindowsApps\winget.exe"
        if (-not (Test-Path $winget)) { $winget = (Get-Command winget -ErrorAction SilentlyContinue).Source }
        if (-not $winget) { throw 'winget not found. Run setup-winget.ps1 first' }
        Write-Host 'Installing uv (winget astral-sh.uv)'
        $uvLog = Join-Path $logDir 'uv-install.log'
        $code = Invoke-Logged $winget @('install', '--id', 'astral-sh.uv', '--exact', '-s', 'winget', '--silent', '--accept-package-agreements', '--accept-source-agreements') $uvLog
        if ($code -ne 0) { throw "winget install astral-sh.uv failed: exit code $code (log: $uvLog)" }
        $links = "$env:LOCALAPPDATA\Microsoft\WinGet\Links"
        if (($env:Path -split ';') -notcontains $links) { $env:Path = "$links;$env:Path" }
        $uv = (Get-Command uv.exe -ErrorAction SilentlyContinue).Source
        if (-not $uv) { throw 'uv not found after winget install. Open a new terminal and rerun this step' }
    }
    Write-Host 'Installing graphify (uv tool, PyPI graphifyy)'
    $installLog = Join-Path $logDir 'graphify-install.log'
    $code = Invoke-Logged $uv @('tool', 'install', '--force', 'graphifyy') $installLog
    if ($code -ne 0) { throw "uv tool install graphifyy failed: exit code $code (log: $installLog)" }
    $graphifyPath = (Get-Command graphify.exe -ErrorAction SilentlyContinue).Source
    if (-not $graphifyPath) { throw "graphify not found after install (uv tool bin: $env:USERPROFILE\.local\bin)" }
}

$version = ((& $graphifyPath --version) -join '').Trim()
if ($LASTEXITCODE -ne 0) { throw "graphify --version failed: exit code $LASTEXITCODE" }
if (-not $version) { throw 'graphify --version returned no version. Reinstall graphifyy' }

# Register the skill with every detected agent. Rerunning is safe: graphify
# install overwrites its own skill files and backs up settings it edits.
# Detection is by executable (lib-agent-detect.ps1), not config folder: a
# folder left by a failed install must not fake registration, and an agent
# installed before its first run has no folder yet. The 'agents' platform is
# the shared ~/.agents/skills folder itself, so it stays folder-based.
$platforms = @(
    @{ Name = 'claude';              Exe = 'claude';   Dir = "$env:USERPROFILE\.claude" }
    @{ Name = 'codex';               Exe = 'codex';    Dir = "$env:USERPROFILE\.codex" }
    @{ Name = 'opencode';            Exe = 'opencode'; Dir = "$env:USERPROFILE\.config\opencode" }
    @{ Name = 'kilo';                Exe = 'kilo';     Dir = "$env:USERPROFILE\.config\kilo" }
    @{ Name = 'gemini';              Exe = 'gemini';   Dir = "$env:USERPROFILE\.gemini" }
    @{ Name = 'antigravity-windows'; Exe = 'agy';      Dir = "$env:USERPROFILE\.gemini\antigravity-cli" }
    @{ Name = 'cursor';              Exe = 'cursor';   Dir = "$env:USERPROFILE\.cursor" }
    @{ Name = 'copilot';             Exe = 'copilot';  Dir = "$env:USERPROFILE\.copilot" }
    @{ Name = 'agents';              Exe = $null;      Dir = "$env:USERPROFILE\.agents" }
)
$setupLog = Join-Path $logDir 'graphify-setup.log'
$registered = @()
foreach ($platform in $platforms) {
    $installed = if ($platform.Exe) { [bool](Get-AgentExePath $platform.Exe) } else { Test-Path $platform.Dir }
    if (-not $installed) {
        if ($platform.Exe -and (Test-Path $platform.Dir)) {
            Write-Warning "graphify: $($platform.Name) config exists ($($platform.Dir)) but the $($platform.Exe) command was not found, registration skipped"
        } else {
            Write-Host "graphify: $($platform.Name) is not installed, registration skipped"
        }
        continue
    }
    Write-Host "Registering the graphify skill: $($platform.Name)"
    $code = Invoke-Logged $graphifyPath @('install', '--platform', $platform.Name) $setupLog
    if ($code -ne 0) { throw "graphify install --platform $($platform.Name) failed: exit code $code (log: $setupLog)" }
    $registered += $platform.Name
}
if (-not $registered) { throw 'No agent executable found. Run the agent steps first' }

Write-Host "$version setup done: $graphifyPath (skill: $($registered -join ', '))"
Write-Host "Update: uv tool upgrade graphifyy, then rerun this step to refresh the skill"
Write-Host "Use: graphify update <project folder>, then open graphify-out\graph.html"
