# silent-log-exception: 재시작 원샷 콘솔 출력
# silent-tray 재시작: 공식 종료 요청 후 새로 시작하고 모니터 응답까지 확인한다.
$ErrorActionPreference = 'Continue'
$port = [int]((Get-Content (Join-Path $PSScriptRoot 'tray-config.json') -Raw | ConvertFrom-Json).monitorPort)
$flag = Join-Path $PSScriptRoot 'tmp\tray-exit.flag'
New-Item -ItemType Directory -Force (Split-Path $flag) | Out-Null
New-Item -ItemType File -Force $flag | Out-Null
for ($i = 0; $i -lt 30; $i++) {
    try {
        Invoke-WebRequest -Uri "http://127.0.0.1:$port/api/status" -TimeoutSec 2 -UseBasicParsing | Out-Null
        Start-Sleep -Seconds 1
    } catch { break }
}
if (Test-Path $flag) { Remove-Item $flag -Force -ErrorAction SilentlyContinue }
schtasks /run /tn silent-tray | Out-Null
for ($i = 0; $i -lt 60; $i++) {
    try {
        $r = Invoke-WebRequest -Uri "http://127.0.0.1:$port/api/status" -TimeoutSec 3 -UseBasicParsing
        if ($r.StatusCode -eq 200) { Write-Host "[silent-tray] restarted, monitor OK"; exit 0 }
    } catch { Start-Sleep -Seconds 1 }
}
Write-Host "[silent-tray] monitor did not respond within 60s"
exit 1
