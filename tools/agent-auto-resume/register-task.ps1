<#
.SYNOPSIS
  2단 폴링 워커를 Windows 작업 스케줄러에 등록한다(멱등).
.DESCRIPTION
  기본 10분 간격으로 poll-worker.ps1 을 창 없이(conhost --headless) 실행한다.
  대기 큐 파일이 없으면 빈 큐로 만든다. 다시 실행하면 같은 이름으로 덮어쓴다.
#>
[CmdletBinding()]
param(
    [int]$IntervalMinutes = 10,
    [string]$TaskName = 'SilentAgentAutoResumePoll',
    [string]$QueuePath = (Join-Path $env:LOCALAPPDATA 'silent-agent-auto-resume\queue.json')
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
. (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'tools\silent-log\silent-log.ps1')

$workerPath = Join-Path $PSScriptRoot 'poll-worker.ps1'
if (-not (Test-Path $workerPath)) { throw "poll-worker.ps1 not found: $workerPath" }

$stateDir = Split-Path -Parent $QueuePath
if (-not (Test-Path $stateDir)) { New-Item -ItemType Directory -Path $stateDir -Force | Out-Null }
if (-not (Test-Path $QueuePath)) {
    [System.IO.File]::WriteAllText(
        $QueuePath, '{"tasks":[]}', (New-Object System.Text.UTF8Encoding($false)))
}

# 평소 작업 중 창과 포커스를 뺏지 않게 conhost --headless 로 실행한다.
$action = New-ScheduledTaskAction -Execute 'conhost.exe' `
    -Argument ('--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File "{0}"' -f $workerPath) `
    -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes $IntervalMinutes)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -StartWhenAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Settings $settings -Principal $principal -Force | Out-Null

Write-LogConsole 'agent-auto-resume' ('registered scheduled task {0} every {1} minutes' -f $TaskName, $IntervalMinutes)
Write-LogConsole 'agent-auto-resume' ('queue: {0}' -f $QueuePath)
Write-LogConsole 'agent-auto-resume' ('worker: {0}' -f $workerPath)
