<#
remote-mcp 분리 재시작 도우미.
호출한 /mcp HTTP 응답이 먼저 끝나도록 지연 뒤 기존 브리지를 멈추고 다시 띄운다.

분리 기동은 WMI(Win32_Process.Create, 숨김 창)로 한다. SSH 세션에서
Start-Process conhost --headless로 띄운 자식은 SSH 연결이 끊길 때 함께
종료돼 재시작이 실행되지 않는 것을 실측했다. WMI로 만든 프로세스는
호출 세션과 분리돼 살아남는다.

다시 띄울 때는 예약 작업 'remote-bridge'가 켜져 있으면 그쪽을 우선한다.
작업이 상시 기동 감독(로그온 트리거, 실패 시 재시작)을 맡기 때문이다.
작업이 없거나 꺼져 있으면 run.ps1을 WMI 숨김으로 직접 띄운다.
#>
param(
    [switch]$Execute,
    [int]$DelaySeconds = 2,
    [int]$Port = 8790,
    [string]$TaskName = 'remote-bridge'
)

$ErrorActionPreference = 'Continue'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $PSBoundParameters.ContainsKey('Port')) {
    try {
        $cfg = Get-Content (Join-Path $here 'config.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($cfg.port) { $Port = [int]$cfg.port }
    } catch { Write-Verbose $_.Exception.Message }
}
$runScript = Join-Path $here 'run.ps1'
$repoRoot = (Resolve-Path (Join-Path $here '..\..\..')).Path
$logDir = Join-Path $repoRoot 'tmp\logs'
if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Force -Path $logDir | Out-Null }
$logPath = Join-Path $logDir 'remote-mcp-restart.log'

$silentLogPath = Join-Path $here '..\..\silent-log\silent-log.ps1'
if (Test-Path -LiteralPath $silentLogPath) { . $silentLogPath }
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host "[$Module] $Msg" }
}

function Write-RestartLog([string]$Msg) {
    Write-LogConsole 'remote-mcp' $Msg
    # 분리 실행은 콘솔이 보이지 않으므로 파일에도 남긴다 (토큰 등 비밀값 없음)
    $line = "$(Get-Date -Format 'yyyy-MM-ddTHH:mm:sszzz') $Msg"
    Add-Content -LiteralPath $logPath -Value $line -Encoding UTF8 -ErrorAction SilentlyContinue  # silent-log-exception: restart log append, not logfmt record
    $logFile = Get-Item -LiteralPath $logPath -ErrorAction SilentlyContinue
    if ($logFile -and $logFile.Length -gt 262144) {
        Get-Content -LiteralPath $logPath -Encoding UTF8 -Tail 200 |
            Set-Content -LiteralPath $logPath -Encoding UTF8 -ErrorAction SilentlyContinue  # silent-log-exception: restart log append, not logfmt record
    }
}

function Start-DetachedHidden {
    [CmdletBinding(SupportsShouldProcess = $true)]
    param([string]$CommandLine)
    # WMI로 만들면 호출 세션(SSH 등)이 끝나도 프로세스가 남는다
    if (-not $PSCmdlet.ShouldProcess($CommandLine, 'Start detached hidden process')) { return $null }
    $startup = ([wmiclass]'Win32_ProcessStartup').CreateInstance()
    $startup.ShowWindow = 0
    $result = ([wmiclass]'Win32_Process').Create($CommandLine, $null, $startup)
    if ($result.ReturnValue -ne 0) {
        throw "WMI process create failed: return=$($result.ReturnValue)"
    }
    return $result.ProcessId
}

function Get-ListenerProcessId {
    $pids = @()
    Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
        ForEach-Object { $pids += $_.OwningProcess }
    return @($pids | Select-Object -Unique)
}

function Wait-Listener([bool]$WantListening, [int]$TimeoutSeconds) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $listening = (Get-ListenerProcessId).Count -gt 0
        if ($listening -eq $WantListening) { return $true }
        Start-Sleep -Milliseconds 500
    }
    return ((Get-ListenerProcessId).Count -gt 0) -eq $WantListening
}

if (-not $Execute) {
    $cmdLine = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "' +
        $MyInvocation.MyCommand.Path + '" -Execute -DelaySeconds ' + $DelaySeconds +
        ' -Port ' + $Port + ' -TaskName "' + $TaskName + '"'
    try {
        $childPid = Start-DetachedHidden $cmdLine
        Write-RestartLog "restart scheduled in ${DelaySeconds}s (detached pid=$childPid)"
    } catch {
        # WMI가 막힌 환경에서는 기존 conhost 분리 실행으로 물러난다
        Write-RestartLog "WMI detach failed ($($_.Exception.Message)), falling back to conhost"
        $null = Start-Process -FilePath 'conhost.exe' -ArgumentList "--headless $cmdLine" -PassThru
        Write-RestartLog "WARNING: restart scheduled in ${DelaySeconds}s via conhost fallback; it may not survive the calling session ending"
    }
    exit 0
}

Start-Sleep -Seconds $DelaySeconds
Write-RestartLog 'restart execute: stopping current bridge'

try {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction Stop
} catch {
    Write-RestartLog "WARNING: Stop-ScheduledTask failed: $($_.Exception.Message)"
}

# 멈출 대상: 브리지로 확인된 포트 수신 프로세스, run.ps1 실행기, 그 자식 python server.py
$processes = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)
$stopIds = @()
foreach ($listenerPid in @(Get-ListenerProcessId)) {
    $owner = $processes | Where-Object { $_.ProcessId -eq $listenerPid } | Select-Object -First 1
    if ($owner -and $owner.Name -in @('python.exe', 'pythonw.exe') -and $owner.CommandLine -like '*server.py*') {
        $stopIds += $listenerPid
    } else {
        Write-RestartLog "ERROR: port $Port is held by a non-bridge process (pid=$listenerPid), aborting restart"
        exit 1
    }
}
$runIds = @($processes | Where-Object {
    $_.ProcessId -ne $PID -and $_.CommandLine -like '*remote-mcp*run.ps1*'
} | ForEach-Object { $_.ProcessId })
$stopIds += $runIds
$stopIds += @($processes | Where-Object {
    $_.ProcessId -ne $PID -and
    $_.Name -in @('python.exe', 'pythonw.exe') -and
    $_.CommandLine -like '*server.py*' -and
    ($_.ParentProcessId -in $runIds -or $_.CommandLine -like '*remote-mcp*server.py*')
} | ForEach-Object { $_.ProcessId })

$stopIds | Select-Object -Unique | ForEach-Object {
    if ($_ -ne $PID) {
        Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue
        Write-RestartLog "stopped PID $_"
    }
}

if (-not (Wait-Listener $false 10)) {
    Write-RestartLog "ERROR: port $Port still listening after stop, giving up"
    exit 1
}

# 예약 작업이 켜져 있으면 작업으로 띄워 감독을 유지한다
$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($task -and $task.State -ne 'Disabled') {
    # 멈춘 작업 상태가 Ready로 돌아올 때까지 잠깐 기다린다 (IgnoreNew 중복 방지)
    $deadline = (Get-Date).AddSeconds(10)
    while ((Get-ScheduledTask -TaskName $TaskName).State -eq 'Running' -and (Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 500
    }
    try {
        Start-ScheduledTask -TaskName $TaskName -ErrorAction Stop
    } catch {
        Write-RestartLog "WARNING: Start-ScheduledTask failed: $($_.Exception.Message)"
    }
    if (Wait-Listener $true 45) {
        Write-RestartLog "bridge restarted via scheduled task '$TaskName' (listener pid=$((Get-ListenerProcessId) -join ','))"
        exit 0
    }
    Write-RestartLog "WARNING: scheduled task '$TaskName' did not bring the bridge up in 45s; direct start loses task supervision until the next restart-bridge run"
}

$runCmd = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "' + $runScript + '" -Supervise'
try {
    $childPid = Start-DetachedHidden $runCmd
    Write-RestartLog "bridge start requested directly (detached pid=$childPid)"
} catch {
    Write-RestartLog "ERROR: direct start failed: $($_.Exception.Message)"
    exit 1
}
if (Wait-Listener $true 20) {
    Write-RestartLog "bridge restarted headless (listener pid=$((Get-ListenerProcessId) -join ','))"
    exit 0
}
Write-RestartLog "ERROR: port $Port not listening 20s after direct start"
exit 1
