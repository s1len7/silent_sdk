# Tray indicator for background services started at logon.
# Shows a traffic-light dot in the tray; the menu lists each service with
# port response, uptime, last stop time, and click-to-restart for stopped ones.
# Runs tools/background-tray/tray-status.ps1 headless, with no console window.

$ErrorActionPreference = 'Stop'

$taskName = 'Background Tray'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$trayScript = Join-Path $repoRoot 'tools\background-tray\tray-status.ps1'
$configFile = Join-Path $repoRoot 'tools\background-tray\tray-config.json'
$taskArgs = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$trayScript`""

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

if (-not (Test-Path -LiteralPath $trayScript -PathType Leaf)) {
    throw "Background tray script is missing: $trayScript"
}
if (-not (Test-Path -LiteralPath $configFile -PathType Leaf)) {
    Set-Content -Path $configFile -Value '{ "pollSeconds": 60 }' -Encoding ASCII
    Write-Host "Tray config created: $configFile"
}

$taskCorrect = Test-TaskCorrect
$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
$running = ($task -and $task.State -eq 'Running')

if ($taskCorrect -and $running) {
    Write-Host 'Background tray indicator is already running, skipped.'
    $global:SetupStepSkipped = $true
    return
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
    Write-Host "Scheduled task registered: $taskName (at logon, headless, restart on failure)"
    if (-not (Test-TaskCorrect)) { throw "Scheduled task $taskName was registered but does not match the expected settings." }
}

$task = Get-ScheduledTask -TaskName $taskName
if ($task.State -ne 'Running') {
    Start-ScheduledTask -TaskName $taskName
    Write-Host "Scheduled task started: $taskName"
}
Write-Host 'Background tray indicator is up.'
