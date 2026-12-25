<#
.SYNOPSIS
  agent-auto-resume 대기 큐에 재개 작업을 안전하게 추가합니다.
.DESCRIPTION
  poll-worker.ps1 과 같은 뮤텍스(Local\SilentAgentAutoResumePoll)를 잡고
  queue.json 을 원자적으로 갱신합니다. 같은 task_id 가 이미 있으면
  기본적으로 건너뛰고, -Force 를 주면 waiting_reset 상태로 덮어씁니다.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$TaskId,

    [Parameter(Mandatory = $true)]
    [string]$NextStep,

    [string]$Agent = 'junie',
    [string]$Repo = 'silent_sdk',
    [string]$ResumeAfter = '',
    [int]$DelayMinutes = 0,
    [int]$MaxAttempts = 3,
    [string[]]$FallbackModels = @(),
    [string]$QueuePath = (Join-Path $env:LOCALAPPDATA 'silent-agent-auto-resume\queue.json'),
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
. (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'tools\silent-log\silent-log.ps1')

if ($TaskId -notmatch '^[A-Za-z0-9._-]+$') {
    throw "Invalid TaskId '$TaskId'. Use only letters, digits, dot, underscore, or hyphen."
}
if ([string]::IsNullOrWhiteSpace($NextStep)) {
    throw 'NextStep must not be empty.'
}

$now = [DateTimeOffset]::Now
if (-not $ResumeAfter) {
    $ResumeAfter = $now.AddMinutes($DelayMinutes).ToString('yyyy-MM-ddTHH:mm:sszzz')
} else {
    [void][DateTimeOffset]::Parse($ResumeAfter)
}

$stateDir = Split-Path -Parent $QueuePath
$mutex = New-Object System.Threading.Mutex($false, 'Local\SilentAgentAutoResumePoll')
if (-not $mutex.WaitOne(10000)) {
    throw 'Timed out waiting for queue mutex.'
}

try {
    if (-not (Test-Path $stateDir)) {
        New-Item -ItemType Directory -Path $stateDir -Force | Out-Null
    }

    $tasks = New-Object System.Collections.ArrayList
    if (Test-Path $QueuePath) {
        $raw = [System.IO.File]::ReadAllText($QueuePath, [System.Text.Encoding]::UTF8)
        if (-not [string]::IsNullOrWhiteSpace($raw)) {
            $parsed = $raw | ConvertFrom-Json
            $existingList = if ($parsed -is [System.Array]) { $parsed } elseif ($parsed.PSObject.Properties.Name -contains 'tasks') { $parsed.tasks } else { @() }
            foreach ($item in @($existingList)) {
                if ($null -ne $item) { [void]$tasks.Add($item) }
            }
        }
    }

    $existingIdx = -1
    for ($i = 0; $i -lt $tasks.Count; $i++) {
        if ($tasks[$i].task_id -eq $TaskId) {
            $existingIdx = $i
            break
        }
    }
    if ($existingIdx -ge 0 -and -not $Force) {
        Write-LogConsole 'agent-auto-resume' ('SKIPPED: task_id={0} already exists (use -Force to replace)' -f $TaskId)
        exit 0
    }

    $entry = [ordered]@{
        task_id      = $TaskId
        agent        = $Agent
        status       = 'waiting_reset'
        checkpoint   = [ordered]@{
            repo      = $Repo
            next_step = $NextStep
        }
        resume_after = $ResumeAfter
        attempt      = 0
        max_attempts = $MaxAttempts
        lock_owner   = $null
        updated_at   = $now.ToString('yyyy-MM-ddTHH:mm:sszzz')
    }
    if ($FallbackModels.Count -gt 0) {
        $entry['fallback_models'] = @($FallbackModels)
    }

    $entryObj = [pscustomobject]$entry
    if ($existingIdx -ge 0) {
        $tasks[$existingIdx] = $entryObj
    } else {
        [void]$tasks.Add($entryObj)
    }

    $queueObj = [pscustomobject]@{ tasks = @($tasks.ToArray()) }
    $tmp = '{0}.tmp-{1}' -f $QueuePath, $PID
    $json = $queueObj | ConvertTo-Json -Depth 10
    [System.IO.File]::WriteAllText($tmp, $json, (New-Object System.Text.UTF8Encoding($false)))
    Move-Item -Path $tmp -Destination $QueuePath -Force

    Write-LogConsole 'agent-auto-resume' ('ENQUEUED: task_id={0} agent={1} resume_after={2}' -f $TaskId, $Agent, $ResumeAfter)
} finally {
    $mutex.ReleaseMutex()
    $mutex.Dispose()
}
