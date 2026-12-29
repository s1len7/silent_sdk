<#
.SYNOPSIS
    pull로 바뀐 브리지 코드에 해당하는 예약 작업만 재시작한다.

.DESCRIPTION
    .githooks/post-merge가 desktop에서 git pull 뒤에 호출한다.
    ORIG_HEAD..HEAD 변경 파일을 경로-예약 작업 매핑과 대조하고,
    돌고 있는 작업만 중지-시작한다. 꺼져 있거나 없는 작업은 건드리지 않는다.
    문서·테스트·config.example.json만 바뀐 경우에는 재시작하지 않는다.
    끄려면 환경변수 SILENT_SDK_SKIP_BRIDGE_RESTART=1을 둔다.
#>
[CmdletBinding()]
param(
    [string]$FromRef = 'ORIG_HEAD',
    [string]$ToRef = 'HEAD',
    [string[]]$ChangedFiles = @(),
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$bridgeDir = $PSScriptRoot
$repoRoot = (Resolve-Path (Join-Path $bridgeDir '..\..\..')).Path
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')
$logPath = Join-Path $repoRoot 'tmp\bridge-restart.log'

function Write-RestartLog {
    param([string]$Level, [string]$Message)
    Write-LogConsole 'bridge-restart' $Message
    Write-LogfmtFile $logPath $Level $Message @{ module = 'bridge-restart' }
}

if ($env:SILENT_SDK_SKIP_BRIDGE_RESTART -eq '1') {
    Write-RestartLog 'info' 'skipped by SILENT_SDK_SKIP_BRIDGE_RESTART=1'
    return
}

# 경로 패턴 -> 재시작할 예약 작업. 공통 코드는 쓰는 쪽 전부 재시작한다.
$allTasks = @(
    'agent-bridge'
    'discord-agent-bridge'
    'slack-relay-bridge'
    'agentpeerchat-relay'
    'reason-duckapi-bridge'
    'freebuff-bridge'
)
$pathMap = [ordered]@{
    '^tools/silent-tray/agent-bridge/(middleware|acp_adapter|approvals|silent_log)\.py$' = $allTasks
    '^tools/silent-tray/agent-bridge/bridge-client/relay_client\.py$'                   = @('discord-agent-bridge', 'agentpeerchat-relay', 'reason-duckapi-bridge')
    '^tools/(silent-log/silent-log|bw-session/Get-SilentSecret)\.ps1$'      = @('discord-agent-bridge', 'slack-relay-bridge', 'agentpeerchat-relay')
    # tools/silent-tray/agent-bridge/telegram/ runs on silent-oracle-1 (systemd user service); no desktop task to restart.
    '^tools/silent-tray/agent-bridge/discord/'                                          = @('discord-agent-bridge')
    '^tools/silent-tray/agent-bridge/slack/'                                            = @('slack-relay-bridge')
    '^tools/silent-tray/agent-bridge/agentpeerchat/'                                    = @('agentpeerchat-relay')
    '^tools/silent-tray/agent-bridge/reason/'                                           = @('reason-duckapi-bridge')
    '^tools/silent-tray/agent-bridge/(freebuff-bridge\.cmd|setup-freebuff-bridge\.ps1)$' = @('freebuff-bridge')
}

function Test-CodeFile {
    param([string]$Path)
    if ($Path -match '(^|/)tests/' -or $Path -match '\.test\.' -or $Path -match '(^|/)test_[^/]+$' -or
        $Path -match '(^|/)(setup-[^/]+|add-bot)\.ps1$' -or $Path -match '\.md$' -or
        $Path -match 'config\.example\.json$') {
        return $false
    }
    return $Path -match '\.(py|mjs|ps1|cmd|bat|json)$'
}

if (-not $ChangedFiles -or $ChangedFiles.Count -eq 0) {
    Push-Location $repoRoot
    try {
        $savedPreference = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        $ChangedFiles = @(git diff --name-only "$FromRef" "$ToRef" 2>$null)
        $ErrorActionPreference = $savedPreference
        if ($LASTEXITCODE -ne 0) {
            Write-RestartLog 'warn' "git diff $FromRef..$ToRef failed; nothing restarted"
            return
        }
    } finally {
        Pop-Location
    }
}

$targets = [System.Collections.Generic.List[string]]::new()
foreach ($file in $ChangedFiles) {
    $normalized = $file -replace '\\', '/'
    if (-not (Test-CodeFile $normalized)) { continue }
    foreach ($pattern in $pathMap.Keys) {
        if ($normalized -match $pattern) {
            foreach ($taskName in $pathMap[$pattern]) {
                if (-not $targets.Contains($taskName)) { $targets.Add($taskName) }
            }
        }
    }
}

# 릴레이가 먼저 뜨도록 공통 순서로 정렬한다.
$targets = [System.Collections.Generic.List[string]]@($allTasks | Where-Object { $targets.Contains($_) })

if ($targets.Count -eq 0) {
    Write-RestartLog 'info' "no bridge code changed ($FromRef..$ToRef); nothing restarted"
    return
}
Write-RestartLog 'info' "restart targets: $($targets -join ', ')"

function Wait-TaskState {
    param([string]$TaskName, [string[]]$States, [int]$TimeoutSec)
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        if ($task -and $States -contains [string]$task.State) { return $true }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

function Test-MiddlewareHealth {
    $configPath = Join-Path $bridgeDir 'config.json'
    $port = 0
    if (Test-Path -LiteralPath $configPath) {
        try {
            $config = Get-Content -LiteralPath $configPath -Raw -Encoding UTF8 | ConvertFrom-Json
            $port = [int]$config.port
        } catch {
            Write-RestartLog 'warn' "config.json port read failed: $($_.Exception.Message)"
        }
    }
    if ($port -le 0) {
        Write-RestartLog 'warn' 'middleware port unknown; health check skipped'
        return 'skipped'
    }
    $deadline = (Get-Date).AddSeconds(15)
    while ((Get-Date) -lt $deadline) {
        try {
            $response = Invoke-WebRequest -Uri "http://127.0.0.1:$port/health" -TimeoutSec 2 -UseBasicParsing
            if ($response.StatusCode -eq 200) { return 'ok' }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    return 'fail'
}

function Test-DiscordReady {
    param([long]$LogOffset)
    $discordLog = Join-Path $bridgeDir 'discord\discord-bridge.log'
    if (-not (Test-Path -LiteralPath $discordLog)) { return 'skipped' }
    # 토큰 로드(bw-session)가 1분 가까이 걸릴 수 있어 넉넉히 기다린다.
    $deadline = (Get-Date).AddSeconds(90)
    while ((Get-Date) -lt $deadline) {
        $stream = [System.IO.File]::Open($discordLog, 'Open', 'Read', 'ReadWrite')
        try {
            if ($stream.Length -lt $LogOffset) { $LogOffset = 0 }
            if ($stream.Length -gt $LogOffset) {
                [void]$stream.Seek($LogOffset, 'Begin')
                $reader = New-Object System.IO.StreamReader($stream, [System.Text.Encoding]::UTF8)
                $newText = $reader.ReadToEnd()
                if ($newText -match 'ready user=') { return 'ok' }
            }
        } finally {
            $stream.Dispose()
        }
        Start-Sleep -Milliseconds 500
    }
    return 'fail'
}

# 작업 중지 뒤 자식 프로세스가 남았는지 명령줄 패턴으로 확인한다.
$processPatterns = @{
    'agent-bridge'      = 'agent-bridge[\\/]+middleware\.py'
    'discord-agent-bridge'  = '(agent-bridge[\\/]+discord[\\/]+run\.ps1|bridge\.py --profile)'
    'slack-relay-bridge'    = 'agent-bridge[\\/]+slack[\\/]+'
    'agentpeerchat-relay'   = 'agent-bridge[\\/]+agentpeerchat[\\/]+'
    'reason-duckapi-bridge'  = 'agent-bridge[\\/]+reason[\\/]+'
    'freebuff-bridge'       = 'freebuff-bridge'
}

function Wait-ProcessExit {
    param([string]$TaskName, [int]$TimeoutSec)
    $pattern = $processPatterns[$TaskName]
    if (-not $pattern) { return $true }
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        $left = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -and $_.CommandLine -match $pattern -and $_.ProcessId -ne $PID })
        if ($left.Count -eq 0) { return $true }
        Start-Sleep -Milliseconds 500
    }
    foreach ($proc in $left) {
        try {
            Stop-Process -Id $proc.ProcessId -Force -ErrorAction Stop
            Write-RestartLog 'warn' "killed leftover process task=$TaskName pid=$($proc.ProcessId)"
        } catch {
            Write-RestartLog 'error' "could not kill leftover pid=$($proc.ProcessId): $($_.Exception.Message)"
            return $false
        }
    }
    return $true
}

$discordLogPath = Join-Path $bridgeDir 'discord\discord-bridge.log'
$discordLogOffset = 0
if (Test-Path -LiteralPath $discordLogPath) {
    $discordLogOffset = (Get-Item -LiteralPath $discordLogPath).Length
}

foreach ($taskName in $targets) {
    $task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if (-not $task) {
        Write-RestartLog 'warn' "task not found, skipped: $taskName"
        continue
    }
    if ([string]$task.State -ne 'Running') {
        Write-RestartLog 'info' "task not running (state=$($task.State)), left as is: $taskName"
        continue
    }
    if ($DryRun) {
        Write-RestartLog 'info' "dry-run: would restart task=$taskName"
        continue
    }
    try {
        Stop-ScheduledTask -TaskName $taskName
        if (-not (Wait-TaskState -TaskName $taskName -States @('Ready', 'Disabled') -TimeoutSec 15)) {
            Write-RestartLog 'error' "task did not stop in 15s: $taskName"
            continue
        }
        if (-not (Wait-ProcessExit $taskName 10)) {
            Write-RestartLog 'error' "leftover process remains, not restarted: $taskName"
            continue
        }
        Start-ScheduledTask -TaskName $taskName
        if (-not (Wait-TaskState -TaskName $taskName -States @('Running') -TimeoutSec 15)) {
            Write-RestartLog 'error' "task did not start in 15s: $taskName"
            continue
        }
        $health = 'skipped'
        if ($taskName -eq 'agent-bridge') { $health = Test-MiddlewareHealth }
        if ($taskName -eq 'discord-agent-bridge') { $health = Test-DiscordReady $discordLogOffset }
        if ($health -eq 'ok') {
            Write-RestartLog 'info' "restarted and verified: $taskName"
        } elseif ($health -eq 'skipped') {
            Write-RestartLog 'info' "restarted, running (no health check): $taskName"
        } else {
            Write-RestartLog 'error' "restarted but health check failed: $taskName"
        }
    } catch {
        Write-RestartLog 'error' "restart failed task=$taskName error=$($_.Exception.Message)"
    }
}
