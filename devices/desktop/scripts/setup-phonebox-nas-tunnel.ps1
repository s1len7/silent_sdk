# Keep the NAS PhoneBox admin page reachable at http://localhost:8770.
# The NAS PhoneBox listens on its own localhost:8770 only, so this PC forwards
# local port 8770 to it over SSH (host alias silent_nas in ~/.ssh/config).
# The tunnel runs as a limited scheduled task in the interactive session
# and starts at logon. No window is shown. The task runs the reconnect
# wrapper run-phonebox-nas-tunnel.ps1 next to this script: conhost drops
# the child exit code, so Task Scheduler restart-on-failure never fires
# and the wrapper restarts ssh itself whenever it exits.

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

$taskName = 'PhoneBox NAS Tunnel'
$sshExe = Join-Path $env:SystemRoot 'System32\OpenSSH\ssh.exe'
$wrapperPath = Join-Path $PSScriptRoot 'run-phonebox-nas-tunnel.ps1'
$taskArgs = '--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File "' + $wrapperPath + '"'
$sshConfig = Join-Path $env:USERPROFILE '.ssh\config'

function Test-SshHostConfigured {
    if (-not (Test-Path -LiteralPath $sshConfig -PathType Leaf)) { return $false }
    $content = [IO.File]::ReadAllText($sshConfig)
    return [bool]($content -match '(?im)^\s*Host\s+([^\r\n]*\s)?silent_nas(\s|$)')
}

function Get-TunnelTask {
    return Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
}

function Test-TaskCorrect {
    $task = Get-TunnelTask
    if (-not $task) { return $false }
    $actions = @($task.Actions)
    if ($actions.Count -ne 1) { return $false }
    if ($actions[0].Execute -ne 'conhost.exe') { return $false }
    if ($actions[0].Arguments -ne $taskArgs) { return $false }
    $triggers = @($task.Triggers)
    if ($triggers.Count -ne 1) { return $false }
    if ($triggers[0].CimClass.CimClassName -ne 'MSFT_TaskLogonTrigger') { return $false }
    if ($task.Principal.LogonType -ne 'Interactive') { return $false }
    if ($task.Principal.RunLevel -ne 'Limited') { return $false }
    if (-not $task.Settings.Enabled) { return $false }
    if ($task.Settings.MultipleInstances -ne 'IgnoreNew') { return $false }
    if ($task.Settings.RestartCount -lt 1) { return $false }
    if ($task.Settings.ExecutionTimeLimit -ne 'PT0S') { return $false }
    return $true
}

function Get-TunnelListener {
    return Get-NetTCPConnection -State Listen -LocalPort 8770 -ErrorAction SilentlyContinue |
        Where-Object { $_.LocalAddress -in @('127.0.0.1', '::1') } |
        Select-Object -First 1
}

function Test-TunnelListening {
    $listener = Get-TunnelListener
    if (-not $listener) { return $false }
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $($listener.OwningProcess)" -ErrorAction SilentlyContinue
    if (-not $proc) { return $false }
    return ($proc.Name -eq 'ssh.exe' -and $proc.CommandLine -match '8770:127\.0\.0\.1:8770' -and $proc.CommandLine -match 'silent_nas')
}

function Test-TunnelHttp {
    try {
        $response = Invoke-WebRequest 'http://localhost:8770/' -UseBasicParsing -TimeoutSec 10
        return ($response.StatusCode -eq 200)
    } catch {
        return $false
    }
}

function Wait-Tunnel {
    $deadline = (Get-Date).AddSeconds(60)
    do {
        if ((Test-TunnelListening) -and (Test-TunnelHttp)) { return $true }
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $deadline)
    return $false
}

if (-not (Test-Path -LiteralPath $sshExe -PathType Leaf)) {
    throw "OpenSSH client is missing: $sshExe"
}
if (-not (Test-Path -LiteralPath $wrapperPath -PathType Leaf)) {
    throw "Reconnect wrapper is missing: $wrapperPath"
}
if (-not (Test-SshHostConfigured)) {
    throw "SSH host alias silent_nas is not configured in $sshConfig. Add it first; this module does not invent NAS connection details."
}

$taskCorrect = Test-TaskCorrect
$task = Get-TunnelTask
$running = ($task -and $task.State -eq 'Running')

if ($taskCorrect -and $running -and (Test-TunnelListening) -and (Test-TunnelHttp)) {
    Write-LogConsole 'setup-phonebox-nas-tunnel' 'PhoneBox NAS tunnel is already running, skipped: http://localhost:8770'
    $global:SetupStepSkipped = $true
    return
}

$listener = Get-TunnelListener
if ($listener -and -not (Test-TunnelListening)) {
    throw "Local port 8770 is already used by process $($listener.OwningProcess), not by the PhoneBox NAS tunnel."
}

if (-not $taskCorrect) {
    if ($running) {
        Stop-ScheduledTask -TaskName $taskName
        # Stop-ScheduledTask does not kill the conhost child, so stop the
        # old tunnel ssh process itself once it is identified as ours.
        $deadline = (Get-Date).AddSeconds(30)
        while ((Get-TunnelListener) -and (Get-Date) -lt $deadline) {
            if (Test-TunnelListening) {
                Stop-Process -Id (Get-TunnelListener).OwningProcess -Force -ErrorAction SilentlyContinue
            }
            Start-Sleep -Seconds 1
        }
        if (Get-TunnelListener) { throw 'Old PhoneBox NAS tunnel did not release local port 8770.' }
    }
    $action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument $taskArgs
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -RestartCount 999 `
        -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Seconds 0) `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger `
        -Principal $principal -Settings $settings -Force | Out-Null
    Write-LogConsole 'setup-phonebox-nas-tunnel' "Scheduled task registered: $taskName (at logon, wrapper reconnects ssh on exit)"
    if (-not (Test-TaskCorrect)) { throw "Scheduled task $taskName was registered but does not match the expected settings." }
}

$task = Get-TunnelTask
if ($task.State -ne 'Running') {
    Start-ScheduledTask -TaskName $taskName
    Write-LogConsole 'setup-phonebox-nas-tunnel' "Scheduled task started: $taskName"
}

if (-not (Wait-Tunnel)) {
    $state = (Get-TunnelTask).State
    throw "PhoneBox NAS tunnel did not answer at http://localhost:8770 within 60 seconds. Task state: $state. Check that the NAS is reachable as silent_nas and its PhoneBox listens on 8770."
}

Write-LogConsole 'setup-phonebox-nas-tunnel' 'PhoneBox NAS tunnel is up: http://localhost:8770'
