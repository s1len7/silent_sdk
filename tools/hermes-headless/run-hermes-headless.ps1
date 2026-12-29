# 세션 0에서 Hermes CLI를 돌리면 게이트웨이가 세션 0에 상주해
# GUI 앱(사용자 세션)이 gateway_other_session 오류로 막힌다.
# 실행 전후 세션 0 게이트웨이를 대조하고, 새로 생긴 것만 정리한다.
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$HermesArgs)
$ErrorActionPreference = 'Stop'
function Get-Session0Gateway {
    @(Get-CimInstance Win32_Process | Where-Object {
        $_.CommandLine -match 'hermes_cli\.main.*gateway run' -and $_.SessionId -eq 0
    } | ForEach-Object { $_.ProcessId })
}
try {
$before = Get-Session0Gateway
& hermes @HermesArgs
$code = $LASTEXITCODE
$after = Get-Session0Gateway | Where-Object { $before -notcontains $_ }
if ($after) {
    Write-Output "cleaning session-0 gateway: $($after -join ',')"
    & hermes gateway stop | Out-Null
    Start-Sleep -Seconds 3
    $left = Get-Session0Gateway | Where-Object { $before -notcontains $_ }
    if ($left) { throw "session-0 gateway still running: $($left -join ',')" }
    Write-Output 'session-0 gateway cleaned'
}
exit $code
} catch {
    Write-Error "[hermes-headless] failed: $($_.Exception.Message)"
    exit 1
}
