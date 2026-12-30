# silent-tray 재시작 원샷: 기존 트레이 종료 후 예약 작업으로 다시 실행하고 모니터 응답까지 확인한다.
$ErrorActionPreference = 'Continue'
schtasks /end /tn silent-tray 2>$null | Out-Null
Start-Sleep -Seconds 2
schtasks /run /tn silent-tray | Out-Null
for ($i = 0; $i -lt 60; $i++) {
    try {
        $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8777/api/status' -TimeoutSec 3 -UseBasicParsing
        if ($r.StatusCode -eq 200) { Write-Host "[silent-tray] restarted, monitor OK"; exit 0 }
    } catch { Start-Sleep -Seconds 1 }
}
Write-Host "[silent-tray] monitor did not respond within 60s"
exit 1
