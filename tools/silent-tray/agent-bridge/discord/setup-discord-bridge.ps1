# Discord 브리지 예약 작업 등록: 로그온 때 창 없이 run.ps1을 실행한다.
# 등록만 하고 시작하지 않는다. 시작은 실기기 테스트 뒤에 따로 한다.
#   -CheckOnly : 등록 상태만 확인하고 아무것도 바꾸지 않는다
#   -Remove    : 예약 작업을 지운다
param(
    [switch]$CheckOnly,
    [switch]$Remove
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')

function Write-BridgeLog {
    param([string]$Message)
    Write-LogConsole 'discord-bridge' $Message
}

$discordTaskName = 'discord-agent-bridge'
$launcher = Join-Path $PSScriptRoot 'run.ps1'
$logPath = Join-Path $PSScriptRoot 'discord-bridge.log'
$expectedArgument = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -BotProfile all -ConfigPath config.json -LogPath `"$logPath`""

$existing = Get-ScheduledTask -TaskName $discordTaskName -ErrorAction SilentlyContinue

if ($CheckOnly) {
    if (-not $existing) {
        Write-BridgeLog "scheduled task '$discordTaskName' is not registered"
        $global:SetupStepSkipped = $true
        return
    }
    $action = $existing.Actions | Select-Object -First 1
    Write-BridgeLog "scheduled task '$discordTaskName' state=$($existing.State) execute=$($action.Execute) argument=$($action.Arguments)"
    if ($action.Execute -notlike '*conhost.exe' -or $action.Arguments -ne $expectedArgument) {
        Write-BridgeLog "scheduled task '$discordTaskName' action differs from expected; run setup-discord-bridge.ps1 to update it"
    }
    $limit = $existing.Settings.ExecutionTimeLimit
    Write-BridgeLog "scheduled task '$discordTaskName' execution_time_limit=$limit triggers=$(@($existing.Triggers).Count)"
    if ($limit -ne 'PT0S') {
        Write-BridgeLog "scheduled task '$discordTaskName' has an execution time limit; run setup-discord-bridge.ps1 to remove it"
    }
    return
}

if ($Remove) {
    if ($existing -and $existing.State -eq 'Running') {
        Write-BridgeLog "scheduled task '$discordTaskName' is running; stop it first: Stop-ScheduledTask -TaskName '$discordTaskName'"
    }
    if (-not $existing) {
        Write-BridgeLog "scheduled task '$discordTaskName' is not registered, nothing to remove"
        $global:SetupStepSkipped = $true
        return
    }
    Unregister-ScheduledTask -TaskName $discordTaskName -Confirm:$false
    if (Get-ScheduledTask -TaskName $discordTaskName -ErrorAction SilentlyContinue) {
        throw "Scheduled task '$discordTaskName' still present after removal"
    }
    Write-BridgeLog "scheduled task '$discordTaskName' removed"
    return
}

if (-not (Test-Path -LiteralPath $launcher)) {
    throw "Launcher not found: $launcher"
}
$action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument $expectedArgument -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
if ($existing -and $existing.State -eq 'Running') {
    Write-BridgeLog "scheduled task '$discordTaskName' is running; the running process keeps the old settings until restarted"
}
# 상시 브리지라 실행 시간 제한을 없앤다 (기본값 PT72H면 3일 뒤 종료됨)
$settings = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $discordTaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null

$registered = Get-ScheduledTask -TaskName $discordTaskName -ErrorAction SilentlyContinue
if (-not $registered) {
    throw "Scheduled task '$discordTaskName' not found after registration"
}
Write-BridgeLog "scheduled task '$discordTaskName' registered (state=$($registered.State), not started)"
Write-BridgeLog 'start it after the live test: Start-ScheduledTask -TaskName ''discord-agent-bridge'''
