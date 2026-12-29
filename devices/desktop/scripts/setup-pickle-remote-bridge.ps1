# pickle-remote-bridge 상시 기동 보장: 예약 작업 'Remote Bridge'를 등록·활성화하고
# 로그온 때 창 없이(conhost --headless) tools/silent-tray/pickle-remote-bridge/run.ps1을 띄운다.
# 실패하면 1분 간격으로 다시 시작한다. 이미 올바르게 떠 있으면 SKIP한다.
# Telemetry: none. 이 스크립트는 로컬 예약 작업만 다루고 외부로 데이터를 보내지 않는다.

# 상태 줄은 silent-log로 남긴다 (셋업 진입점이 먼저 불러오고, 단독 실행이면 여기서 불러온다)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'

$taskName = 'Remote Bridge'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$bridgeDir = Join-Path $repoRoot 'tools\silent-tray\pickle-remote-bridge'
$runScript = Join-Path $bridgeDir 'run.ps1'
$configFile = Join-Path $bridgeDir 'config.json'
$configExample = Join-Path $bridgeDir 'config.example.json'
$taskArgs = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$runScript`" -Supervise"

$bridgePort = 8790
try {
    $cfg = Get-Content $configFile -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($cfg.port) { $bridgePort = [int]$cfg.port }
} catch { Write-Verbose $_.Exception.Message }

function Get-PortOwner {
    $conn = Get-NetTCPConnection -LocalPort $bridgePort -State Listen -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if (-not $conn) { return $null }
    return Get-CimInstance Win32_Process -Filter "ProcessId=$($conn.OwningProcess)" -ErrorAction SilentlyContinue
}

function Test-BridgeListening {
    # 포트 수신만으로는 부족하다. 브리지 python server.py인지 정체까지 확인한다.
    $owner = Get-PortOwner
    return ($null -ne $owner -and $owner.Name -in @('python.exe', 'pythonw.exe') -and
        $owner.CommandLine -like '*server.py*')
}

function Test-TaskShape {
    # 모양(동작·트리거·주체·감독 설정)이 맞는지만 본다. 다르면 아래에서 다시 등록한다.
    $task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if (-not $task) { return $false }
    $actions = @($task.Actions)
    if ($actions.Count -ne 1) { return $false }
    if ($actions[0].Execute -ne 'conhost.exe') { return $false }
    if ($actions[0].Arguments -ne $taskArgs) { return $false }
    $triggers = @($task.Triggers)
    if ($triggers.Count -ne 1) { return $false }
    if ($triggers[0].CimClass.CimClassName -ne 'MSFT_TaskLogonTrigger') { return $false }
    if (-not $triggers[0].Enabled) { return $false }
    if ($triggers[0].UserId -and $triggers[0].UserId -notlike "*\$env:USERNAME" -and
        $triggers[0].UserId -ne $env:USERNAME) { return $false }
    if ($task.Principal.LogonType -ne 'Interactive') { return $false }
    if ($task.Principal.RunLevel -ne 'Limited') { return $false }
    if ($task.Principal.UserId -and $task.Principal.UserId -notlike "*\$env:USERNAME" -and
        $task.Principal.UserId -ne $env:USERNAME) { return $false }
    if ($task.Settings.MultipleInstances -ne 'IgnoreNew') { return $false }
    if ($task.Settings.RestartCount -ne 999) { return $false }
    if ("$($task.Settings.RestartInterval)" -ne 'PT1M') { return $false }
    if ("$($task.Settings.ExecutionTimeLimit)" -ne 'PT0S') { return $false }
    return $true
}

if (-not (Test-Path -LiteralPath $runScript -PathType Leaf)) {
    throw "Bridge run script is missing: $runScript"
}
if (-not (Test-Path -LiteralPath $configFile -PathType Leaf)) {
    Copy-Item -LiteralPath $configExample -Destination $configFile
    Write-LogConsole 'setup-pickle-remote-bridge' "Bridge config created from example: $configFile (host is loopback; adjust allowlist actions and host before exposing through a reverse proxy)"
}

$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
$shapeOk = Test-TaskShape
$enabled = ($task -and $task.State -ne 'Disabled')
$running = ($task -and $task.State -eq 'Running')
$listening = Test-BridgeListening

if ($shapeOk -and $enabled -and $running -and $listening) {
    Write-LogConsole 'setup-pickle-remote-bridge' 'Remote Bridge task is already running and listening, skipped.'
    $global:SetupStepSkipped = $true
    return
}

if (-not $shapeOk) {
    $action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument $taskArgs
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -RestartCount 999 `
        -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Seconds 0) `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger `
        -Principal $principal -Settings $settings -Force | Out-Null
    Write-LogConsole 'setup-pickle-remote-bridge' "Scheduled task registered: $taskName (at logon, headless, restart on failure)"
    if (-not (Test-TaskShape)) { throw "Scheduled task $taskName was registered but does not match the expected settings." }
    $task = Get-ScheduledTask -TaskName $taskName
    $enabled = ($task.State -ne 'Disabled')
    $running = ($task.State -eq 'Running')
}

if (-not $enabled) {
    Enable-ScheduledTask -TaskName $taskName | Out-Null
    Write-LogConsole 'setup-pickle-remote-bridge' "Scheduled task enabled: $taskName"
    $task = Get-ScheduledTask -TaskName $taskName
    $running = ($task.State -eq 'Running')
}

if (-not $running) {
    $owner = Get-PortOwner
    if ($owner) {
        if (Test-BridgeListening) {
            # 수동 기동 프로세스가 포트를 잡고 있다. 감독 인계가 안 된 상태를 성공으로 숨기지 않는다.
            throw "Port $bridgePort is held by a manually started bridge (pid=$($owner.ProcessId)) while task '$taskName' is not running. Run tools\silent-tray\pickle-remote-bridge\restart-bridge.ps1 to hand over supervision to the task."
        }
        throw "Port $bridgePort is held by another process (pid=$($owner.ProcessId), $($owner.Name))."
    }
    Start-ScheduledTask -TaskName $taskName
    Write-LogConsole 'setup-pickle-remote-bridge' "Scheduled task started: $taskName"
}

$deadline = (Get-Date).AddSeconds(45)
while (-not (Test-BridgeListening) -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 500 }
if (Test-BridgeListening) {
    Write-LogConsole 'setup-pickle-remote-bridge' "Remote Bridge is listening on port $bridgePort."
} else {
    throw "Remote Bridge is not listening on port $bridgePort 45s after start (check REMOTE_BRIDGE_TOKEN and run.ps1 output)."
}
