# Token is loaded via env -> Bitwarden CLI (bw-session).
# -Supervise: 서버가 종료하면 1s → 5s → 30s 백오프로 최대 3회 다시 띄운다.
# 예약 작업 동작은 conhost --headless라 자식 종료 코드가 작업 결과에 전파되지
# 않아(실측 LastTaskResult=0), 작업의 실패 재시작만으로는 감독이 되지 않는다.
# 3회째 재시작도 실패하면 자동 재시작을 멈추고 실패를 한 번만 기록한다 (§5).
# 60초 이상 정상 동작한 뒤의 종료는 새 실패로 세지 않고 실패 횟수를 초기화한다.
param([switch]$Supervise)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')
. (Join-Path $repoRoot 'tools\bw-session\Get-SilentSecret.ps1')

function Invoke-BridgeOnce {
    # 이미 떠 있으면 중복 기동하지 않는다 (예약 작업 수동 실행·재시작 겹침 방지)
    $bridgePort = 8790
    try {
        $bridgeCfg = Get-Content (Join-Path $PSScriptRoot 'config.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($bridgeCfg.port) { $bridgePort = [int]$bridgeCfg.port }
    } catch { Write-Verbose $_.Exception.Message }
    $already = Get-NetTCPConnection -LocalPort $bridgePort -State Listen -ErrorAction SilentlyContinue
    if ($already) {
        $owner = Get-CimInstance Win32_Process -Filter "ProcessId=$($already[0].OwningProcess)" -ErrorAction SilentlyContinue
        if ($owner -and $owner.Name -in @('python.exe', 'pythonw.exe') -and $owner.CommandLine -like '*server.py*') {
            Write-LogConsole 'remote-mcp' "SKIP: bridge already listening on port $bridgePort (pid=$($already[0].OwningProcess)), not starting a duplicate."
            $script:BridgeSkipped = $true
            return 0
        }
        Write-LogConsole 'remote-mcp' "ERROR: port $bridgePort is already in use by another process (pid=$($already[0].OwningProcess))."
        return 1
    }

    $token = Get-SilentSecret -Name 'REMOTE_BRIDGE_TOKEN'
    if (-not $token) {
        Write-LogConsole 'remote-mcp' 'ERROR: REMOTE_BRIDGE_TOKEN not found (env, Bitwarden bw-session).'
        return 1
    }
    $env:REMOTE_BRIDGE_TOKEN = $token

    Set-Location $PSScriptRoot
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe')
    )
    $python = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $python) {
        $cmd = Get-Command python -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source -notlike '*\WindowsApps\*') {
            $python = $cmd.Source
        }
    }
    if (-not $python) {
        $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
        if ($pyLauncher) {
            Write-LogConsole 'remote-mcp' 'starting server.py via py -3'
            & $pyLauncher.Source -3 server.py
            return $LASTEXITCODE
        }
        Write-LogConsole 'remote-mcp' 'ERROR: real Python executable not found (checked LOCALAPPDATA Python311-313, PATH non-WindowsApps, and py -3).'
        return 1
    }
    Write-LogConsole 'remote-mcp' "starting server.py via $python"
    & $python server.py
    $serverExit = $LASTEXITCODE
    Write-LogConsole 'remote-mcp' "server.py exited with code $serverExit"
    return $serverExit
}

$backoffSeconds = @(1, 5, 30)
$healthySeconds = 60
$failures = 0
while ($failures -le $backoffSeconds.Count) {
    $startedAt = Get-Date
    $script:BridgeSkipped = $false
    $code = Invoke-BridgeOnce
    if ($code -eq 0 -and $script:BridgeSkipped) {
        # 이미 다른 브리지가 떠 있어 SKIP한 경우다. 감독을 그쪽에 넘기고 끝낸다.
        exit 0
    }
    if (-not $Supervise) {
        # 정상 종료(0)도 상시 기동 관점에서는 재시작 대상이라 실패로 보고한다.
        if ($code -eq 0) { exit 1 }
        exit $code
    }
    $ranSeconds = [int]((Get-Date) - $startedAt).TotalSeconds
    if ($ranSeconds -ge $healthySeconds) { $failures = 0 }
    if ($failures -ge $backoffSeconds.Count) {
        Write-LogConsole 'remote-mcp' "supervise: giving up after $($backoffSeconds.Count) restarts (last exit=$code, ran ${ranSeconds}s)"
        exit 1
    }
    $wait = $backoffSeconds[$failures]
    $failures++
    Write-LogConsole 'remote-mcp' "supervise: restarting server in ${wait}s (attempt $failures of $($backoffSeconds.Count), last exit=$code, ran ${ranSeconds}s)"
    Start-Sleep -Seconds $wait
}
