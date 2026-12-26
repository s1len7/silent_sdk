<#
.SYNOPSIS
  2단 폴링 워커: 대기 큐에 재개 시각이 지난 작업이 있을 때만 에이전트를 1회 호출한다.
.DESCRIPTION
  1단(0토큰): 큐 JSON에서 status=waiting_reset 이고 now >= resume_after 인
  작업을 찾는다. 없으면 LLM 호출 없이 즉시 종료한다.
  2단: due 작업 1건을 running 으로 잠그고 OpenAgentRelay
  (/v1/chat/completions)로 junie -> kilo -> freebuff 순서로 시도한다.
  전부 실패하면 지수 백오프로 waiting_reset 으로 되돌리고,
  max_attempts 에 닿으면 blocked_human 으로 전환한다.
  스키마는 docs/architecture/agent-auto-resume.md 를 따른다.
#>
[CmdletBinding()]
param(
    [string]$QueuePath = (Join-Path $env:LOCALAPPDATA 'silent-agent-auto-resume\queue.json'),
    [string]$RelayConfigPath = '',
    [int]$TimeoutSec = 600,
    [string]$SlackTokenEnv = 'SLACK_BOT_TOKEN_SILENT', # secret-ok: intentional, tracked in improvement item 1.1
    [string]$SlackChannel = ''
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
if (-not $RelayConfigPath) {
    $RelayConfigPath = Join-Path $PSScriptRoot '..\open-agent-relay\config.json'
}

$stateDir = Split-Path -Parent $QueuePath
$logPath = Join-Path $stateDir 'poll.log'

. (Join-Path $PSScriptRoot '..\silent-log\silent-log.ps1')

function Write-ResumeLog {
    param([string]$Level, [string]$Message, [string]$TaskId = '')
    # 파일 로그는 logfmt 한 줄. 비밀값과 작업 본문은 남기지 않는다.
    $fields = [ordered]@{ module = 'agent-auto-resume' }
    if ($TaskId) { $fields['task_id'] = $TaskId }
    try { Write-LogfmtFile -Path $logPath -Level $Level -Msg $Message -Fields $fields } catch { Write-Verbose "Log write failed: $_" }  # 로그 실패가 본 작업을 죽이지 않는다.
}

function Save-Queue {
    param($Queue)
    # 임시 파일에 쓴 뒤 교체해 중간에 죽어도 큐가 깨지지 않게 한다.
    if (-not (Test-Path $stateDir)) { New-Item -ItemType Directory -Path $stateDir -Force | Out-Null }
    $tmp = '{0}.tmp-{1}' -f $QueuePath, $PID
    $json = $Queue | ConvertTo-Json -Depth 10
    [System.IO.File]::WriteAllText($tmp, $json, (New-Object System.Text.UTF8Encoding($false)))
    Move-Item -Path $tmp -Destination $QueuePath -Force
}

function Get-Prop {
    param($Obj, [string]$Name, $Default = $null)
    if ($null -ne $Obj -and $Obj.PSObject.Properties.Name -contains $Name) { return $Obj.$Name }
    return $Default
}

function Sync-Prop {
    param($Obj, [string]$Name, $Value)
    if ($Obj.PSObject.Properties.Name -contains $Name) { $Obj.$Name = $Value }
    else { $Obj | Add-Member -NotePropertyName $Name -NotePropertyValue $Value }
}

function Send-BlockedAlert {
    param(
        $Task,
        [string]$TaskId,
        [string]$Reason,
        [string]$Channel = '',
        [string]$TokenEnv = 'SLACK_BOT_TOKEN_SILENT' # secret-ok: intentional, tracked in improvement item 1.1
    )
    if (Get-Prop -Obj $Task -Name 'notified_blocked_at' -Default $null) { return }
    if (-not $Channel) { $Channel = [string]$env:AGENT_RESUME_SLACK_CHANNEL }
    if (-not $Channel) {
        Write-ResumeLog -Level 'warn' -Message 'blocked_human Slack alert skipped: AGENT_RESUME_SLACK_CHANNEL not set' -TaskId $TaskId
        return
    }
    $token = [System.Environment]::GetEnvironmentVariable($TokenEnv)
    if (-not $token) {
        Write-ResumeLog -Level 'warn' -Message ('blocked_human Slack alert skipped: env {0} not set' -f $TokenEnv) -TaskId $TaskId
        return
    }
    $shortReason = $Reason
    if ($shortReason.Length -gt 240) { $shortReason = $shortReason.Substring(0, 240) }
    $msg = "[agent-auto-resume] blocked_human: task_id=$TaskId`nreason: $shortReason"
    try {
        $payload = @{ channel = $Channel; text = $msg } | ConvertTo-Json -Compress
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($payload)
        $resp = Invoke-RestMethod -Method Post `
            -Uri 'https://slack.com/api/chat.postMessage' `
            -Headers @{ Authorization = 'Bearer ' + $token } `
            -ContentType 'application/json; charset=utf-8' `
            -Body $bytes -TimeoutSec 15
        if ($resp.ok) {
            Sync-Prop -Obj $Task -Name 'notified_blocked_at' -Value ([DateTimeOffset]::Now.ToString('yyyy-MM-ddTHH:mm:sszzz'))
            Write-ResumeLog -Level 'info' -Message 'Sent blocked_human Slack alert' -TaskId $TaskId
        } else {
            Write-ResumeLog -Level 'warn' -Message ('Slack alert failed: {0}' -f $resp.error) -TaskId $TaskId
        }
    } catch {
        Write-ResumeLog -Level 'warn' -Message ('Slack alert request failed: {0}' -f $_.Exception.Message) -TaskId $TaskId
    }
}

# 단일 실행 락: 작업 스케줄러가 겹쳐 깨워도 한 번만 돈다.
$mutex = New-Object System.Threading.Mutex($false, 'Local\SilentAgentAutoResumePoll')
if (-not $mutex.WaitOne(0)) { exit 0 }

try {
    if (-not (Test-Path $QueuePath)) { exit 0 }
    $raw = [System.IO.File]::ReadAllText($QueuePath, [System.Text.Encoding]::UTF8)
    if ([string]::IsNullOrWhiteSpace($raw)) { exit 0 }
    $parsed = $raw | ConvertFrom-Json
    if ($parsed -is [System.Array]) {
        $queue = [pscustomobject]@{ tasks = @($parsed) }
    } else {
        $queue = $parsed
        if (-not ($queue.PSObject.Properties.Name -contains 'tasks')) {
            $queue | Add-Member -NotePropertyName tasks -NotePropertyValue @()
        }
    }
    $tasks = @($queue.tasks)
    if ($tasks.Count -eq 0) { exit 0 }

    $now = [DateTimeOffset]::Now
    $due = $null
    foreach ($task in ($tasks | Sort-Object { Get-Prop -Obj $_ -Name 'resume_after' -Default '' })) {
        $status = Get-Prop -Obj $task -Name 'status' -Default ''
        $attempt = [int](Get-Prop -Obj $task -Name 'attempt' -Default 0)
        $maxAttempts = [int](Get-Prop -Obj $task -Name 'max_attempts' -Default 3)
        if ($attempt -ge $maxAttempts) { continue }
        $resumeAfter = Get-Prop -Obj $task -Name 'resume_after' -Default $null
        $isDue = $false
        if ($status -eq 'waiting_reset' -and $resumeAfter) {
            $isDue = $now -ge [DateTimeOffset]::Parse([string]$resumeAfter)
        } elseif ($status -eq 'running') {
            # 잠근 채 2시간 넘게 멈춘 작업은 죽은 실행으로 보고 회수한다.
            $updated = Get-Prop -Obj $task -Name 'updated_at' -Default $null
            if ($updated) { $isDue = $now -ge [DateTimeOffset]::Parse([string]$updated).AddHours(2) }
        }
        if ($isDue) { $due = $task; break }
    }
    if ($null -eq $due) { exit 0 }

    $taskId = [string](Get-Prop -Obj $due -Name 'task_id' -Default '')
    if ($taskId -notmatch '^[A-Za-z0-9._-]+$') {
        Write-ResumeLog -Level 'error' -Message 'Skipped due task with invalid task_id'
        exit 1
    }
    $checkpoint = Get-Prop -Obj $due -Name 'checkpoint' -Default $null
    $nextStep = if ($checkpoint) { [string](Get-Prop -Obj $checkpoint -Name 'next_step' -Default '') } else { '' }
    if ([string]::IsNullOrWhiteSpace($nextStep)) {
        Sync-Prop -Obj $due -Name 'status' -Value 'blocked_human'
        Sync-Prop -Obj $due -Name 'last_error' -Value 'checkpoint.next_step is empty'
        Sync-Prop -Obj $due -Name 'updated_at' -Value $now.ToString('yyyy-MM-ddTHH:mm:sszzz')
        Send-BlockedAlert -Task $due -TaskId $taskId -Reason 'checkpoint.next_step is empty' -Channel $SlackChannel -TokenEnv $SlackTokenEnv
        Save-Queue $queue
        Write-ResumeLog -Level 'error' -Message 'Task blocked: checkpoint.next_step is empty' -TaskId $taskId
        exit 2
    }

    # 먼저 잠그고 시도 횟수를 올려, 호출 중 죽어도 중복 실행되지 않게 한다.
    $attempt = [int](Get-Prop -Obj $due -Name 'attempt' -Default 0) + 1
    $maxAttempts = [int](Get-Prop -Obj $due -Name 'max_attempts' -Default 3)
    Sync-Prop -Obj $due -Name 'status' -Value 'running'
    Sync-Prop -Obj $due -Name 'attempt' -Value $attempt
    Sync-Prop -Obj $due -Name 'lock_owner' -Value ('{0}:{1}' -f $env:COMPUTERNAME, $PID)
    Sync-Prop -Obj $due -Name 'updated_at' -Value $now.ToString('yyyy-MM-ddTHH:mm:sszzz')
    Save-Queue $queue

    $relay = [System.IO.File]::ReadAllText($RelayConfigPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
    $relayHost = [string](Get-Prop -Obj $relay -Name 'host' -Default '127.0.0.1')
    $relayPort = [int](Get-Prop -Obj $relay -Name 'port' -Default 0)
    $relayToken = [string](Get-Prop -Obj $relay -Name 'token' -Default '')
    if (-not $relayPort -or -not $relayToken) { throw 'Relay config is missing port or token' }

    $models = @()
    $agent = [string](Get-Prop -Obj $due -Name 'agent' -Default 'junie')
    if ($agent) { $models += $agent }
    foreach ($fallback in @('junie', 'kilo', 'freebuff')) {
        if ($models -notcontains $fallback) { $models += $fallback }
    }
    $customFallbacks = Get-Prop -Obj $due -Name 'fallback_models' -Default $null
    if ($customFallbacks) {
        $models = @($agent) + @($customFallbacks | Where-Object { $_ -ne $agent })
    }

    $checkpointJson = $checkpoint | ConvertTo-Json -Depth 10 -Compress
    $prompt = @"
You are resuming a paused task (task_id=$taskId, attempt $attempt of $maxAttempts).
Checkpoint: $checkpointJson
Next step: $nextStep
Do only the next step. Do not perform irreversible actions (deletion, payment,
external sending, permission changes); if one is required, stop and say so.
Report what you did and the result concisely.
"@

    $lastError = ''
    foreach ($model in $models) {
        try {
            $body = @{
                model    = $model
                messages = @(@{ role = 'user'; content = $prompt })
            } | ConvertTo-Json -Depth 10
            $bytes = [System.Text.Encoding]::UTF8.GetBytes($body)
            $response = Invoke-RestMethod -Method Post `
                -Uri ('http://{0}:{1}/v1/chat/completions' -f $relayHost, $relayPort) `
                -Headers @{ Authorization = 'Bearer ' + $relayToken } `
                -ContentType 'application/json; charset=utf-8' `
                -Body $bytes -TimeoutSec $TimeoutSec
            $content = [string]$response.choices[0].message.content
            if ([string]::IsNullOrWhiteSpace($content)) { throw 'Empty response content' }
            if ($content.Length -gt 4000) { $content = $content.Substring(0, 4000) }
            $doneAt = [DateTimeOffset]::Now
            Sync-Prop -Obj $due -Name 'status' -Value 'done'
            Sync-Prop -Obj $due -Name 'lock_owner' -Value $null
            Sync-Prop -Obj $due -Name 'last_model' -Value $model
            Sync-Prop -Obj $due -Name 'last_result' -Value $content
            Sync-Prop -Obj $due -Name 'last_error' -Value $null
            Sync-Prop -Obj $due -Name 'updated_at' -Value $doneAt.ToString('yyyy-MM-ddTHH:mm:sszzz')
            Save-Queue $queue
            Write-ResumeLog -Level 'info' -Message ('Task completed via model {0}' -f $model) -TaskId $taskId
            Write-Output $content
            exit 0
        } catch {
            $lastError = $_.Exception.Message
            if ($lastError.Length -gt 500) { $lastError = $lastError.Substring(0, 500) }
            Write-ResumeLog -Level 'warn' -Message ('Model {0} failed, trying fallback' -f $model) -TaskId $taskId
        }
    }

    $failedAt = [DateTimeOffset]::Now
    Sync-Prop -Obj $due -Name 'lock_owner' -Value $null
    Sync-Prop -Obj $due -Name 'last_error' -Value $lastError
    Sync-Prop -Obj $due -Name 'updated_at' -Value $failedAt.ToString('yyyy-MM-ddTHH:mm:sszzz')
    if ($attempt -ge $maxAttempts) {
        Sync-Prop -Obj $due -Name 'status' -Value 'blocked_human'
        Send-BlockedAlert -Task $due -TaskId $taskId -Reason $lastError -Channel $SlackChannel -TokenEnv $SlackTokenEnv
        Save-Queue $queue
        Write-ResumeLog -Level 'error' -Message 'Task blocked after max attempts; human action required' -TaskId $taskId
    } else {
        $backoffMinutes = @(5, 15, 45, 120)[[Math]::Min($attempt - 1, 3)]
        Sync-Prop -Obj $due -Name 'status' -Value 'waiting_reset'
        Sync-Prop -Obj $due -Name 'resume_after' -Value $failedAt.AddMinutes($backoffMinutes).ToString('yyyy-MM-ddTHH:mm:sszzz')
        Save-Queue $queue
        Write-ResumeLog -Level 'warn' -Message ('Task rescheduled with {0} minute backoff' -f $backoffMinutes) -TaskId $taskId
    }
    exit 2
} catch {
    Write-ResumeLog -Level 'error' -Message ('Poll worker failed: {0}' -f $_.Exception.Message)
    exit 1
} finally {
    $mutex.ReleaseMutex()
    $mutex.Dispose()
}
