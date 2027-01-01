# 에이전트(Junie, Cline 등) 예약 작업을 자식 콘솔 창 없이 등록한다.
# 핵심: LogonType S4U로 세션 0에서 실행한다. conhost --headless만으로는
# 부모 콘솔만 숨겨지고, 에이전트가 도구 실행마다 만드는 자식 콘솔이
# 대화형 세션(세션 1)에 창으로 떴다 사라진다.
# 사용법:
#   .\register-agent-task.ps1 -TaskName m11-junie-x -CommandLine 'junie --task "..." > tmp\x.log 2>&1' -WorkingDirectory $env:USERPROFILE\silent_sdk
#   .\register-agent-task.ps1 -TaskName tmp-x -ScriptPath C:\path\run.ps1
# 일회성 작업은 -Start 여부와 관계없이 끝나면 스스로 지워진다. 상시 작업만 -KeepTask.
# 같은 이름으로 다시 등록하면 기존 작업을 덮어쓴다(고정 이름 재사용). 매번 새 이름을 짓지 않는다.
[CmdletBinding(DefaultParameterSetName = 'Command')]
param(
    [Parameter(Mandatory = $true)][string]$TaskName,
    [Parameter(Mandatory = $true, ParameterSetName = 'Command')][string]$CommandLine,
    [Parameter(Mandatory = $true, ParameterSetName = 'Script')][string]$ScriptPath,
    [string]$WorkingDirectory = '',
    [switch]$Start,
    [switch]$KeepTask,
    [switch]$UserSession
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\..\devices\_shared\lib-autostart.ps1')
. (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'tools\silent-log\silent-log.ps1')
# 기본은 일회성이다: -Start 여부와 관계없이 끝나면 스스로 지운다.
# 상시 작업만 -KeepTask를 명시한다. 찌꺼기는 만드는 쪽에서 막는다.
$oneShot = -not $KeepTask
if ($PSCmdlet.ParameterSetName -eq 'Script') {
    if (-not (Test-Path $ScriptPath)) { throw "script not found: $ScriptPath" }
    if ($oneShot) {
        $scriptEsc = $ScriptPath -replace "'", "''"
        $nameEsc = $TaskName -replace "'", "''"
        $argument = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -Command `"& '$scriptEsc'; Unregister-ScheduledTask -TaskName '$nameEsc' -Confirm:`$false`""
    } else {
        $argument = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$ScriptPath`""
    }
} else {
    $cd = if ($WorkingDirectory) { "cd /d `"$WorkingDirectory`" && " } else { '' }
    if ($CommandLine -notmatch '>') {
        $logDir = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'tmp'
        New-Item -ItemType Directory -Force $logDir | Out-Null
        $logPath = Join-Path $logDir "agent-headless-$TaskName.log"
        $rotateHelper = Join-Path $PSScriptRoot 'rotate-log.ps1'
        # 실행 전에 1 MB × 3개 보관 · 회전본 14일 삭제(silent-log Invoke-LogRotation)로 회전한다.
        $CommandLine = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$rotateHelper`" -Path `"$logPath`" & $CommandLine >> `"$logPath`" 2>&1"
    }
    $argument = "--headless cmd.exe /c $cd$CommandLine"
    if ($oneShot) { $argument += " & schtasks /delete /tn `"$TaskName`" /f >nul 2>&1" }
}
# S4U: 비밀번호 저장 없이 세션 0에서 실행. 자식 콘솔이 사용자 화면에 생기지 않는다.
Register-AutostartTask -TaskName $TaskName -Execute 'conhost.exe' -Argument $argument `
    -Trigger None -LogonType $(if ($UserSession) { 'Interactive' } else { 'S4U' }) -RunLevel Limited
$task = Get-ScheduledTask -TaskName $TaskName
$expectedLogon = if ($UserSession) { 'Interactive' } else { 'S4U' }
if ($task.Principal.LogonType -ne $expectedLogon) { throw "LogonType is $($task.Principal.LogonType), expected $expectedLogon" }
Write-LogConsole 'agent-headless' "registered $TaskName LogonType=$expectedLogon"
if ($Start) { Start-ScheduledTask -TaskName $TaskName; Write-LogConsole 'agent-headless' "started $TaskName" }
