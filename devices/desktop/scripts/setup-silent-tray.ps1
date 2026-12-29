# Tray indicator for background services started at logon.
# Shows a traffic-light dot in the tray; the menu lists each service with
# port response, uptime, last stop time, and click-to-restart for stopped ones.
# Runs tools/silent-tray/tray-status.ps1 headless, with no console window.
# The tray also starts monitor-server.py (port 8777, token required) so a
# phone on the same Wi-Fi can start/stop the watched services. The inbound
# firewall rule for it is limited to the local subnet.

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

$taskName = 'silent-tray'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$trayScript = Join-Path $repoRoot 'tools\silent-tray\tray-status.ps1'
$configFile = Join-Path $repoRoot 'tools\silent-tray\tray-config.json'
$taskArgs = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$trayScript`""

$monitorScript = Join-Path $repoRoot 'tools\silent-tray\monitor-server.py'
$monitorPort = 8777
$firewallRule = 'silent-tray Monitor (8777)'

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
    return $true
}

function Grant-WatchedTaskAccess {
    # Tasks registered by an admin setup give the user read-only access, so
    # the tray (limited token) cannot enable/start them on click. Grant the
    # user full access on every watched task plus the tray task itself.
    # Returns how many tasks were changed.
    $names = @($taskName)
    try {
        $cfg = Get-Content $configFile -Raw -Encoding UTF8 | ConvertFrom-Json
        $names += @($cfg.services | ForEach-Object { [string]$_.task } | Where-Object { $_ })
    } catch { Write-Verbose $_.Exception.Message }
    $sid = (New-Object System.Security.Principal.NTAccount($env:USERNAME)).Translate(
        [System.Security.Principal.SecurityIdentifier]).Value
    $svc = New-Object -ComObject Schedule.Service
    $svc.Connect()
    $folder = $svc.GetFolder('\')
    $changed = 0
    foreach ($name in ($names | Select-Object -Unique)) {
        try {
            $task = $folder.GetTask($name)
            $full = $task.GetSecurityDescriptor(15)
            if ($full -notlike "*FA;;;$sid*") {
                $new = $full.Replace("(A;;FR;;;$sid)", "(A;;FA;;;$sid)")
                # flags 0 with the full SDDL; flags 4 fails with invalid parameter
                $task.SetSecurityDescriptor($new, 0)
                $changed++
                Write-LogConsole 'setup-silent-tray' "Task access granted to $env:USERNAME`: $name"
            }
        } catch {
            Write-Warning "Could not grant task access for '$name': $($_.Exception.Message)"
        }
    }
    return $changed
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
        Write-LogConsole 'setup-silent-tray' "Firewall rule added: $firewallRule (TCP $monitorPort, local subnet only)"
    } else {
        Write-Warning "Firewall rule '$firewallRule' is missing and this session is not admin; phone access may be blocked. Re-run setup as admin once."
    }
}
if (-not (Test-Path -LiteralPath $configFile -PathType Leaf)) {
    Set-Content -Path $configFile -Value '{ "pollSeconds": 60 }' -Encoding ASCII
    Write-LogConsole 'setup-silent-tray' "Tray config created: $configFile"
}

$grantedCount = Grant-WatchedTaskAccess
$taskCorrect = Test-TaskCorrect
$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
$running = ($task -and $task.State -eq 'Running')

if ($taskCorrect -and $running -and $grantedCount -eq 0 -and (Test-MonitorListening)) {
    Write-LogConsole 'setup-silent-tray' 'Background tray indicator is already running, skipped.'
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
    $action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument $taskArgs
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -RestartCount 999 `
        -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Seconds 0) `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger `
        -Principal $principal -Settings $settings -Force | Out-Null
    Write-LogConsole 'setup-silent-tray' "Scheduled task registered: $taskName (at logon, headless, restart on failure)"
    if (-not (Test-TaskCorrect)) { throw "Scheduled task $taskName was registered but does not match the expected settings." }
}

$task = Get-ScheduledTask -TaskName $taskName
if ($task.State -ne 'Running') {
    Start-ScheduledTask -TaskName $taskName
    Write-LogConsole 'setup-silent-tray' "Scheduled task started: $taskName"
}
$deadline = (Get-Date).AddSeconds(10)
while (-not (Test-MonitorListening) -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 500 }
if (Test-MonitorListening) {
    Write-LogConsole 'setup-silent-tray' "Monitor page server is listening on port $monitorPort."
} else {
    Write-Warning "Monitor page server is not listening on port $monitorPort (pythonw missing?). Tray menu 'Copy iPhone monitor URL' gives the phone address once it is up."
}
Write-LogConsole 'setup-silent-tray' 'Background tray indicator is up.'
