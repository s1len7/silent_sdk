# Tray indicator for background services started at logon.
# Shows a traffic-light dot in the tray; the menu lists each service with
# port response, uptime, last stop time, and click-to-restart for stopped ones.
# Runs tools/silent-hub/platform-windows/tray-status.ps1 headless, with no console window.
# The tray also starts monitor-server.py (port 8777, token required) so a
# phone on the same Wi-Fi can start/stop the watched services. The inbound
# firewall rule for it is limited to the local subnet.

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
. (Join-Path $repoRoot 'tools\shared\lib-autostart.ps1')

$taskName = 'silent-hub'
$restartTaskName = 'silent-hub-restart'
$trayScript = Join-Path $repoRoot 'tools\silent-hub\platform-windows\tray-status.ps1'
$configFile = Join-Path $repoRoot 'tools\silent-hub\tray-config.json'
$taskArgs = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$trayScript`""

$restartScript = Join-Path $repoRoot 'tools\silent-hub\restart-hub.ps1'
$restartArgs = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$restartScript`""
$monitorScript = Join-Path $repoRoot 'tools\silent-hub\monitor-server.py'
$monitorPort = 8777
$firewallRule = 'silent-hub Monitor (8777)'

function Test-IsAdmin {
    return ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Test-MonitorListening {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect('127.0.0.1', $monitorPort, $null, $null)
        if ($iar.AsyncWaitHandle.WaitOne(500)) { $client.EndConnect($iar); return $true }
        return $false
    } catch { return $false } finally { $client.Close() }
}

function Test-FirewallRule {
    $rule = Get-NetFirewallRule -DisplayName $firewallRule -ErrorAction SilentlyContinue
    return ($null -ne $rule -and "$($rule.Enabled)" -eq 'True')
}

function Test-TaskCorrect {
    $task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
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
    if ($task.Settings.RestartCount -ne 3) { return $false }
    return $true
}

function Test-RestartTaskCorrect {
    # 재시작 도우미 전용 예약 작업: 트레이 Job 밖에서 restart-hub.ps1을
    # 실행해 업데이트·메뉴 재시작 뒤에도 허브가 돌아오게 한다.
    $task = Get-ScheduledTask -TaskName $restartTaskName -ErrorAction SilentlyContinue
    if (-not $task) { return $false }
    $actions = @($task.Actions)
    if ($actions.Count -ne 1) { return $false }
    if ($actions[0].Execute -ne 'conhost.exe') { return $false }
    if ($actions[0].Arguments -ne $restartArgs) { return $false }
    if ($task.Principal.LogonType -ne 'Interactive') { return $false }
    if ($task.Principal.RunLevel -ne 'Limited') { return $false }
    return $true
}

function Grant-WatchedTaskAccess {
    # Tasks registered by an admin setup give the user read-only access, so
    # the tray (limited token) cannot enable/start them on click. Grant the
    # user full access on every watched task plus the tray task itself.
    # Returns how many tasks were changed.
    $names = @($taskName, $restartTaskName)
    try {
        $cfg = Get-Content $configFile -Raw -Encoding UTF8 | ConvertFrom-Json
        $names += @($cfg.services | ForEach-Object { [string]$_.task } | Where-Object { $_ })
        # Windows Sandbox launch task (tray-config exemptTasks) is started from the Services tab too.
        $names += @('Sandbox')
    } catch { Write-Verbose $_.Exception.Message }
    return Grant-AutostartTaskAccess -TaskName $names -Module 'setup-silent-hub'
}

if (-not (Test-Path -LiteralPath $trayScript -PathType Leaf)) {
    throw "Background tray script is missing: $trayScript"
}
if (-not (Test-Path -LiteralPath $monitorScript -PathType Leaf)) {
    throw "Background tray monitor server is missing: $monitorScript"
}
if (-not (Test-FirewallRule)) {
    if (Test-IsAdmin) {
        New-NetFirewallRule -DisplayName $firewallRule -Direction Inbound -Action Allow `
            -Protocol TCP -LocalPort $monitorPort -RemoteAddress LocalSubnet -Profile Any | Out-Null
        Write-LogConsole 'setup-silent-hub' "Firewall rule added: $firewallRule (TCP $monitorPort, local subnet only)"
    } else {
        Write-Warning "Firewall rule '$firewallRule' is missing and this session is not admin; phone access may be blocked. Re-run setup as admin once."
    }
}
if (-not (Test-Path -LiteralPath $configFile -PathType Leaf)) {
    Set-Content -Path $configFile -Value '{ "pollSeconds": 60 }' -Encoding ASCII
    Write-LogConsole 'setup-silent-hub' "Tray config created: $configFile"
}

$grantedCount = Grant-WatchedTaskAccess
$taskCorrect = Test-TaskCorrect
$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
$running = ($task -and $task.State -eq 'Running')

if ($taskCorrect -and (Test-RestartTaskCorrect) -and $running -and $grantedCount -eq 0 -and (Test-MonitorListening)) {
    Write-LogConsole 'setup-silent-hub' 'Background tray indicator is already running, skipped.'
    $global:SetupStepSkipped = $true
    return
}

if ($taskCorrect -and $running) {
    # Tray is up but the monitor server is not (older tray, or it died).
    # Restart the tray so it launches the server with it.
    Stop-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    Get-CimInstance Win32_Process |
        Where-Object { $_.CommandLine -like '*tray-status.ps1*' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 2
}

if (-not $taskCorrect) {
    Register-AutostartTask -TaskName $taskName -Execute 'conhost.exe' -Argument $taskArgs `
        -TriggerUser $env:USERNAME -LogonType Interactive -RunLevel Limited `
        -MultipleInstances IgnoreNew -RestartCount 3 -RestartIntervalMinutes 1 `
        -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries -StartWhenAvailable
    Write-LogConsole 'setup-silent-hub' "Scheduled task registered: $taskName (at logon, headless, restart on failure)"
    if (-not (Test-TaskCorrect)) { throw "Scheduled task $taskName was registered but does not match the expected settings." }
}

if (-not (Test-RestartTaskCorrect)) {
    $restartAction = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument $restartArgs
    $restartPrincipal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
    $restartSettings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew `
        -ExecutionTimeLimit (New-TimeSpan -Minutes 5) `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    Register-ScheduledTask -TaskName $restartTaskName -Action $restartAction `
        -Principal $restartPrincipal -Settings $restartSettings -Force | Out-Null
    Write-LogConsole 'setup-silent-hub' "Scheduled task registered: $restartTaskName (restart helper, headless)"
    if (-not (Test-RestartTaskCorrect)) { throw "Scheduled task $restartTaskName was registered but does not match the expected settings." }
}

$task = Get-ScheduledTask -TaskName $taskName
if ($task.State -ne 'Running') {
    Start-ScheduledTask -TaskName $taskName
    Write-LogConsole 'setup-silent-hub' "Scheduled task started: $taskName"
}
$deadline = (Get-Date).AddSeconds(10)
while (-not (Test-MonitorListening) -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 500 }
if (Test-MonitorListening) {
    Write-LogConsole 'setup-silent-hub' "Monitor page server is listening on port $monitorPort."
} else {
    Write-Warning "Monitor page server is not listening on port $monitorPort (pythonw missing?). Tray menu 'Copy iPhone monitor URL' gives the phone address once it is up."
}
Write-LogConsole 'setup-silent-hub' 'Background tray indicator is up.'
