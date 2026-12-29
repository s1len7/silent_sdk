# headless-duckapi 로컬 API 서버를 로그온 예약 작업으로 등록한다.
# duck.ai 무료 모델을 OpenAI 호환 API(127.0.0.1:14675)로 연다. 코드는
# tools/headless-duckapi에 있고 의존성이 없어 node만 있으면 된다.
# Telemetry: 없음 (duck.ai 요청만 보낸다)
# Ads: 없음
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')

$taskName = 'headless-duckapi'
$runScript = Join-Path $repoRoot 'tools\headless-duckapi\run.ps1'

$healthy = $false
try { $healthy = (Invoke-WebRequest -Uri 'http://127.0.0.1:14675/health' -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200 } catch { $healthy = $false }
$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($task -and $healthy) {
    Write-LogConsole 'headless-duckapi' 'already registered and healthy, skipped'
    $global:SetupStepSkipped = $true
    return
}

$action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$runScript`""
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName $taskName
Write-LogConsole 'headless-duckapi' 'registered and started'
