# silent-log-exception: 재시작 원샷 콘솔 출력
# silent-hub 재시작: 공식 종료 요청 후 이전 인스턴스가 완전히 끝날 때까지 기다렸다가
# 예약 작업(없으면 직접 실행)으로 다시 시작하고 모니터 응답까지 확인한다.
$ErrorActionPreference = 'Continue'
$cfg = Get-Content (Join-Path $PSScriptRoot 'tray-config.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$port = [int]$cfg.monitorPort
$taskName = [string]$cfg.taskName
$repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$flag = Join-Path $repoRoot 'tmp\tray-exit.flag'
New-Item -ItemType Directory -Force (Split-Path $flag) | Out-Null
New-Item -ItemType File -Force $flag | Out-Null

try { . (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1') } catch { Write-Verbose $_.Exception.Message }
function Write-RestartLog {
    param([string]$Level, [string]$Msg)
    try {
        Write-LogfmtFile (Join-Path $repoRoot 'tmp\logs\restart-hub.log') $Level $Msg @{}
    } catch { $null = $_ }
}
Write-RestartLog 'info' 'restart-started'

function Test-TrayRunning {
    if ($taskName) {
        try {
            $task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
            if ($null -ne $task -and [string]$task.State -eq 'Running') { return $true }
        } catch { Write-Verbose $_.Exception.Message }
    }
    $proc = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match '^(powershell|pwsh)(\.exe)?$' -and $_.CommandLine -like '*tray-status.ps1*' } |
        Select-Object -First 1
    return ($null -ne $proc)
}

$taskExists = $false
if ($taskName) {
    try { $taskExists = ($null -ne (Get-ScheduledTask -TaskName $taskName -ErrorAction Stop)) }
    catch { $taskExists = $false }
}

# 1) 공식 종료 요청: 트레이가 플래그를 보고 정리·종료할 때까지 모니터가 내려가는지 본다.
$down = $false
for ($i = 0; $i -lt 12; $i++) {
    try {
        Invoke-WebRequest -Uri "http://127.0.0.1:$port/api/status" -TimeoutSec 2 -UseBasicParsing | Out-Null
        Start-Sleep -Seconds 1
    } catch { $down = $true; break }
}
if (-not $down) {
    # 플래그를 모르는 구버전 트레이 폴백: 강제 종료 후 재시작한다.
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match '^(powershell|pwsh)(\.exe)?$' -and $_.CommandLine -like '*tray-status.ps1*' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Milliseconds 800
}
# 2) 예약 작업은 MultipleInstances=IgnoreNew라서 이전 인스턴스가 Running이면
#    새 시작 요청이 무시된다. 이전 트레이(와 싱글톤 락)가 끝날 때까지 기다린다.
for ($i = 0; $i -lt 80; $i++) {
    if (-not (Test-TrayRunning)) { break }
    Start-Sleep -Milliseconds 250
}
# 이전 트레이가 완전히 끝난 뒤에만 종료 요청 플래그를 지운다.
if (Test-Path $flag) { Remove-Item $flag -Force -ErrorAction SilentlyContinue }

# 3) 다시 시작: 예약 작업이 있으면 상태를 확인하며 재요청하고, 없으면 직접 띄운다.
if ($taskExists) {
    schtasks /run /tn $taskName | Out-Null
    for ($i = 0; $i -lt 24; $i++) {
        Start-Sleep -Milliseconds 500
        if (Test-TrayRunning) { break }
        if (($i -eq 7) -or ($i -eq 15)) { schtasks /run /tn $taskName | Out-Null }
    }
} else {
    $trayScript = Join-Path $PSScriptRoot 'platform-windows\tray-status.ps1'
    if (Test-Path -LiteralPath $trayScript) {
        Start-Process conhost.exe -ArgumentList '--headless', 'powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $trayScript
    }
}

# 4) 모니터가 다시 응답할 때까지 최대 45초 확인한다.
$deadline = (Get-Date).AddSeconds(45)
while ((Get-Date) -lt $deadline) {
    try {
        $r = Invoke-WebRequest -Uri "http://127.0.0.1:$port/api/status" -TimeoutSec 3 -UseBasicParsing
        if ($r.StatusCode -eq 200) {
            Write-RestartLog 'info' 'restart-ok'
            Write-Host "[silent-hub] restarted, monitor OK"; exit 0
        }
    } catch { Start-Sleep -Seconds 1 }
}
Write-RestartLog 'error' 'restart-monitor-timeout'
try {
    $queuePath = Join-Path $repoRoot 'tmp\tray-notice-queue.jsonl'
    $notice = @{
        title = 'silent-hub'
        text  = '재시작 뒤 모니터가 45초 안에 응답하지 않았습니다. tmp/logs/restart-hub.log를 확인하세요.'
        level = 'Error'
    } | ConvertTo-Json -Compress
    [System.IO.File]::AppendAllText($queuePath, $notice + "`n",
        (New-Object System.Text.UTF8Encoding($false)))
} catch { Write-Verbose $_.Exception.Message }
Write-Host "[silent-hub] monitor did not respond within 45s"
exit 1
