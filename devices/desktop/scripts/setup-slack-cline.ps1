# Connect Cline CLI to Slack Socket Mode so the Cline bot answers in the channel.
# Tokens live in silent_sdk .env (CLINE_SLACK_BOT_TOKEN, CLINE_SLACK_APP_TOKEN);
# this module only pre-creates the key names and registers the logon task.
# The task runs tools/slack-cline/run.ps1 headless, with no console window.

$ErrorActionPreference = 'Stop'

$taskName = 'Slack Cline'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$runScript = Join-Path $repoRoot 'tools\slack-cline\run.ps1'
$envFile = Join-Path $repoRoot '.env'
$compactTaskName = 'Slack Cline Compact'
$compactScript = Join-Path $repoRoot 'tools\slack-cline\compact.ps1'
$compactArgs = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$compactScript`" -Auto"
$taskArgs = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$runScript`""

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

function Test-EnvKeySet {
    if (-not (Test-Path -LiteralPath $envFile -PathType Leaf)) { return $false }
    $content = [IO.File]::ReadAllText($envFile)
    return ($content -match '(?m)^CLINE_SLACK_BOT_TOKEN=' -and $content -match '(?m)^CLINE_SLACK_APP_TOKEN=')
}


function Test-CompactTaskCorrect {
    $task = Get-ScheduledTask -TaskName $compactTaskName -ErrorAction SilentlyContinue
    if (-not $task) { return $false }
    $actions = @($task.Actions)
    if ($actions.Count -ne 1) { return $false }
    if ($actions[0].Execute -ne 'conhost.exe') { return $false }
    if ($actions[0].Arguments -ne $compactArgs) { return $false }
    $triggers = @($task.Triggers)
    if ($triggers.Count -ne 1) { return $false }
    if ($triggers[0].Repetition.Interval -ne 'PT1H') { return $false }
    if (-not $triggers[0].Enabled) { return $false }
    if ($task.Principal.LogonType -ne 'Interactive') { return $false }
    if ($task.Principal.RunLevel -ne 'Limited') { return $false }
    if (-not (Test-Path -LiteralPath $compactScript -PathType Leaf)) { return $false }
    if (-not $task.Settings.Enabled) { return $false }
    return $true
}

function Register-CompactTask {
    if (Test-CompactTaskCorrect) { return }
    $action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument $compactArgs
    $start = (Get-Date).Date.AddHours((Get-Date).Hour + 1)
    $trigger = New-ScheduledTaskTrigger -Once -At $start -RepetitionInterval (New-TimeSpan -Hours 1) -RepetitionDuration (New-TimeSpan -Days 3650)
    $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
    Register-ScheduledTask -TaskName $compactTaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
    Write-Host "Scheduled task registered: $compactTaskName (hourly auto compact, headless)"
    if (-not (Test-CompactTaskCorrect)) { throw "Scheduled task $compactTaskName was registered but does not match the expected settings." }
}

if (-not (Test-Path -LiteralPath $runScript -PathType Leaf)) {
    throw "Slack Cline runner is missing: $runScript"
}
if (-not (Get-Command cline.cmd -ErrorAction SilentlyContinue)) {
    Write-Host 'Cline CLI is not installed, skipped. Run setup-cline-cli first.'
    $global:SetupStepSkipped = $true
    return
}

function Test-ConnectorRunning {
    # cline connect daemonizes: the launcher exits and the connector stays.
    $proc = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match 'connect slack' } | Select-Object -First 1
    return [bool]$proc
}

$taskCorrect = Test-TaskCorrect
$running = Test-ConnectorRunning

if ($taskCorrect -and (Test-CompactTaskCorrect) -and $running -and (Test-EnvKeySet)) {
    Write-Host 'Slack Cline connection is already running, skipped.'
    $global:SetupStepSkipped = $true
    return
}

if (-not (Test-EnvKeySet)) {
    if (-not (Test-Path -LiteralPath $envFile)) { New-Item -ItemType File -Path $envFile | Out-Null }
    $content = [IO.File]::ReadAllText($envFile)
    $add = @()
    if ($content -notmatch '(?m)^CLINE_SLACK_BOT_TOKEN=') { $add += 'CLINE_SLACK_BOT_TOKEN=' }
    if ($content -notmatch '(?m)^CLINE_SLACK_APP_TOKEN=') { $add += 'CLINE_SLACK_APP_TOKEN=' }
    Add-Content -Path $envFile -Value $add -Encoding ASCII
    Write-Host "Token key names pre-created in $envFile. Fill in the values to connect."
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

if (-not (Test-ConnectorRunning)) {
    Start-ScheduledTask -TaskName $taskName
    Write-Host "Scheduled task started: $taskName"
}
Register-CompactTask
Write-Host 'Slack Cline task is set. If tokens are empty, fill them in .env and restart the task.'
