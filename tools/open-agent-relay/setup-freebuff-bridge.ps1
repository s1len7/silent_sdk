# Setup the Freebuff-OWUI bridge (https://github.com/tgvdufuture/Freebuff-OWUI,
# AGPL-3.0) as a logon scheduled task. The bridge code itself is cloned to
# %USERPROFILE%\Freebuff-OWUI and is not vendored into this repository; only
# the install procedure lives here. The bridge drives the Freebuff CLI in a
# PTY and exposes an OpenAI-compatible endpoint on 127.0.0.1:7799 for
# OpenAgentRelay. It must run in the interactive session: from session 0 it
# cannot read the keychain token. Freebuff login is not configured here.
# Inside the bridge Freebuff works without approval prompts, so the folder
# bound by the relay is the permission boundary.

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')

$bridgeDir = Join-Path $env:USERPROFILE 'Freebuff-OWUI'
$relayDir = Join-Path $env:USERPROFILE 'silent_sdk\tools\open-agent-relay'
$wrapper = Join-Path $relayDir 'freebuff-bridge.cmd'
$taskName = 'Freebuff Bridge'

foreach ($dir in "$env:ProgramFiles\nodejs", "$env:APPDATA\npm") {
    if (($env:Path -split ';') -notcontains $dir) { $env:Path = "$dir;$env:Path" }
}

# A disabled task means the user turned the bridge off on purpose
# (2026-12-24). Setup must not resurrect it: re-registering would restore
# the enabled logon trigger and the next boot would start it again.
# Re-enable the task manually to bring the bridge back.
$existingTask = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($existingTask -and -not $existingTask.Settings.Enabled) {
    Write-LogConsole 'freebuff-bridge' 'task disabled by user, skipped (bridge intentionally off)'
    $global:SetupStepSkipped = $true
    return
}

$installed = Test-Path (Join-Path $bridgeDir 'src\server.ts')
$modulesReady = Test-Path (Join-Path $bridgeDir 'node_modules')
$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
$healthy = $false
try {
    $healthy = (Invoke-WebRequest -Uri 'http://127.0.0.1:7799/health' -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200
} catch { $healthy = $false }

if ($installed -and $modulesReady -and $task -and $healthy) {
    Write-LogConsole 'freebuff-bridge' 'already installed and healthy, skipped'
    $global:SetupStepSkipped = $true
    return
}

if (-not $installed) {
    $git = (Get-Command git.exe -ErrorAction SilentlyContinue).Source
    if (-not $git) { throw 'git not found. Run the git setup step first' }
    Write-LogConsole 'freebuff-bridge' 'cloning Freebuff-OWUI'
    & $git clone https://github.com/tgvdufuture/Freebuff-OWUI.git $bridgeDir
    if ($LASTEXITCODE -ne 0) { throw "git clone failed: exit code $LASTEXITCODE" }
}

if (-not $modulesReady) {
    $npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
    if (-not $npm) { throw 'npm not found. Run setup-nodejs.ps1 first to install Node.js' }
    Write-LogConsole 'freebuff-bridge' 'installing Freebuff-OWUI dependencies'
    Push-Location $bridgeDir
    try {
        & $npm install --loglevel error
        if ($LASTEXITCODE -ne 0) { throw "npm install failed: exit code $LASTEXITCODE" }
    } finally { Pop-Location }
}

if (-not (Test-Path $wrapper)) {
    throw "Bridge wrapper not found: $wrapper (part of tools/open-agent-relay)"
}

$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c `"$wrapper`"" -WorkingDirectory $bridgeDir
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 0) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Force | Out-Null
Write-LogConsole 'freebuff-bridge' "registered logon task: $taskName"

# Session 0 (SSH) cannot start the interactive task usefully; the bridge
# also cannot read the keychain token there. Start only in a desktop session.
if ([Diagnostics.Process]::GetCurrentProcess().SessionId -eq 0) {
    Write-LogConsole 'freebuff-bridge' 'session 0: bridge task registered but not started (starts at next logon)'
    return
}
if (-not $healthy) {
    Start-ScheduledTask -TaskName $taskName
    Start-Sleep -Seconds 5
    try {
        $healthy = (Invoke-WebRequest -Uri 'http://127.0.0.1:7799/health' -UseBasicParsing -TimeoutSec 10).StatusCode -eq 200
    } catch { $healthy = $false }
    if (-not $healthy) { throw 'Freebuff bridge did not answer /health after start' }
}
Write-LogConsole 'freebuff-bridge' 'setup done: http://127.0.0.1:7799'
