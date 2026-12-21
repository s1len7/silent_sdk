# Connect the Hermes gateway to Slack Socket Mode so the Hermes bot answers
# in the channel. Tokens live in silent_sdk .env (HERMES_SLACK_BOT_TOKEN,
# HERMES_SLACK_APP_TOKEN); this module only pre-creates the key names and
# registers the logon task. The task runs tools/slack-hermes/run.ps1
# headless, which maps HERMES_SLACK_* to SLACK_* in the gateway process.
# The Hermes login item (Startup\Hermes_Gateway.vbs) starts the gateway
# without the mapped tokens and would race the task, so it is removed here
# (kept as a .bak beside it). A Hermes update may restore it; rerunning
# this module removes it again.

$ErrorActionPreference = 'Stop'

$taskName = 'Slack Hermes'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$runScript = Join-Path $repoRoot 'tools\slack-hermes\run.ps1'
$envFile = Join-Path $repoRoot '.env'
$compactTaskName = 'Slack Hermes Compact'
$compactScript = Join-Path $repoRoot 'tools\slack-hermes\compact.ps1'
$compactArgs = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$compactScript`" -Auto"
$taskArgs = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$runScript`""
$startupDir = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup'
$startupVbs = Join-Path $startupDir 'Hermes_Gateway.vbs'
$gatewayLauncher = Join-Path $env:LOCALAPPDATA 'hermes\gateway-service\Hermes_Gateway.vbs'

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

function Test-EnvKey {
    if (-not (Test-Path -LiteralPath $envFile -PathType Leaf)) { return $false }
    $content = [IO.File]::ReadAllText($envFile)
    # run.ps1 resolves allowed users from AGENT_SLACK_ALLOWED_CHANNEL (auto or channel IDs) and stops the gateway when it is empty.
    return ($content -match '(?m)^HERMES_SLACK_BOT_TOKEN=' -and $content -match '(?m)^HERMES_SLACK_APP_TOKEN=') -and ($content -match '(?m)^AGENT_SLACK_ALLOWED_CHANNEL=.+$')
}

function Test-GatewayRunning {
    $proc = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match 'hermes_cli\.main gateway run' } | Select-Object -First 1
    return [bool]$proc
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
    throw "Slack Hermes runner is missing: $runScript"
}
if (-not (Test-Path -LiteralPath $gatewayLauncher -PathType Leaf)) {
    Write-Host 'Hermes gateway launcher is not installed, skipped. Run setup-hermes-agent and hermes gateway install first.'
    $global:SetupStepSkipped = $true
    return
}

$taskCorrect = Test-TaskCorrect
$running = Test-GatewayRunning
$startupPresent = Test-Path -LiteralPath $startupVbs -PathType Leaf

if ($taskCorrect -and (Test-CompactTaskCorrect) -and $running -and -not $startupPresent -and (Test-EnvKey)) {
    Write-Host 'Slack Hermes connection is already running, skipped.'
    $global:SetupStepSkipped = $true
    return
}

if (-not (Test-EnvKey)) {
    if (-not (Test-Path -LiteralPath $envFile)) { New-Item -ItemType File -Path $envFile | Out-Null }
    $content = [IO.File]::ReadAllText($envFile)
    $add = @()
    if ($content -notmatch '(?m)^HERMES_SLACK_BOT_TOKEN=') { $add += 'HERMES_SLACK_BOT_TOKEN=' }
    if ($content -notmatch '(?m)^HERMES_SLACK_APP_TOKEN=') { $add += 'HERMES_SLACK_APP_TOKEN=' }
    if ($content -notmatch '(?m)^AGENT_SLACK_ALLOWED_CHANNEL=') { $add += 'AGENT_SLACK_ALLOWED_CHANNEL=auto' }
    if ($add.Count -gt 0) {
        Add-Content -Path $envFile -Value $add -Encoding ASCII
        Write-Host "Token key names pre-created in $envFile. Fill in the values to connect."
    }
}

if ($startupPresent) {
    $backup = Join-Path $startupDir 'Hermes_Gateway.original.vbs.bak'
    if (-not (Test-Path -LiteralPath $backup)) {
        Copy-Item -LiteralPath $startupVbs -Destination $backup
        Write-Host "Original Hermes login item backed up: $backup"
    }
    Remove-Item -LiteralPath $startupVbs
    Write-Host "Hermes login item removed so only the wrapper task starts the gateway: $startupVbs"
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

if (-not (Test-GatewayRunning)) {
    Start-ScheduledTask -TaskName $taskName
    Write-Host "Scheduled task started: $taskName"
} elseif (-not $taskCorrect -or $startupPresent) {
    Write-Host 'Hermes gateway is already running without the wrapper. Restart it to load the Slack tokens: hermes gateway stop, then Start-ScheduledTask -TaskName ''Slack Hermes''.'
}
Register-CompactTask
Write-Host 'Slack Hermes task is set. If tokens or AGENT_SLACK_ALLOWED_CHANNEL are empty, fill them in .env and restart the task.'
