# 에이전트(Junie, Cline 등) 예약 작업을 자식 콘솔 창 없이 등록한다.
# 핵심: LogonType S4U로 세션 0에서 실행한다. conhost --headless만으로는
# 부모 콘솔만 숨겨지고, 에이전트가 도구 실행마다 만드는 자식 콘솔이
# 대화형 세션(세션 1)에 창으로 떴다 사라진다.
# 사용법:
#   .\register-agent-task.ps1 -TaskName m11-junie-x -CommandLine 'junie --task "..." > tmp\x.log 2>&1' -WorkingDirectory $env:USERPROFILE\silent_sdk
#   .\register-agent-task.ps1 -TaskName tmp-x -ScriptPath C:\path\run.ps1
[CmdletBinding(DefaultParameterSetName = 'Command')]
param(
    [Parameter(Mandatory = $true)][string]$TaskName,
    [Parameter(Mandatory = $true, ParameterSetName = 'Command')][string]$CommandLine,
    [Parameter(Mandatory = $true, ParameterSetName = 'Script')][string]$ScriptPath,
    [string]$WorkingDirectory = '',
    [switch]$Start
)
$ErrorActionPreference = 'Stop'
. (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'tools\silent-log\silent-log.ps1')
if ($PSCmdlet.ParameterSetName -eq 'Script') {
    if (-not (Test-Path $ScriptPath)) { throw "script not found: $ScriptPath" }
    $argument = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$ScriptPath`""
} else {
    $cd = if ($WorkingDirectory) { "cd /d `"$WorkingDirectory`" && " } else { '' }
    $argument = "--headless cmd.exe /c $cd$CommandLine"
}
$action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument $argument
# S4U: 비밀번호 저장 없이 세션 0에서 실행. 자식 콘솔이 사용자 화면에 생기지 않는다.
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited
Register-ScheduledTask -TaskName $TaskName -Action $action -Principal $principal -Force | Out-Null
$task = Get-ScheduledTask -TaskName $TaskName
if ($task.Principal.LogonType -ne 'S4U') { throw "LogonType is $($task.Principal.LogonType), expected S4U" }
Write-LogConsole 'headless-agent' "registered $TaskName LogonType=S4U"
if ($Start) { Start-ScheduledTask -TaskName $TaskName; Write-LogConsole 'headless-agent' "started $TaskName" }
