# safe_pull_receiver 실행기 — 예약 작업(safe-pull-receiver)이 로그온 때 헤드리스로 띄운다.
# 토큰은 Get-SilentSecret(Vaultwarden)로 읽어 환경변수로만 넘기고 로그에 남기지 않는다.
# 기본은 dry-run이고, 실제 pull은 -Apply를 준 실행에서만 한다.
param([switch]$Apply)

$ErrorActionPreference = 'Continue'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
. (Join-Path $root 'tools\bw-session\Get-SilentSecret.ps1')
. (Join-Path $root 'tools\silent-log\silent-log.ps1')

$logDir = Join-Path $root 'tmp\logs'
if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }
$log = Join-Path $logDir 'safe-pull-receiver.log'
$logFull = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($log)

# 수신기 출력을 한 줄씩 회전 로그에 남긴다(silent-log 기준 1 MB × 3개 보관, 회전본 14일 삭제).
function Write-ReceiverLogLine([string]$Line) {
    Invoke-LogRotation -FullPath $logFull
    [System.IO.File]::AppendAllText($logFull, $Line + "`n", (New-Object System.Text.UTF8Encoding($false)))  # silent-log-exception: already logfmt line, rotated via Invoke-LogRotation above
}

$env:LOCAL_UPDATE_TOKEN = Get-SilentSecret -Name 'LOCAL_UPDATE_TOKEN'
if ([string]::IsNullOrWhiteSpace($env:LOCAL_UPDATE_TOKEN)) {
    Write-LogfmtFile $log 'error' 'start_failed' @{ reason = 'token_not_configured' }
    exit 1
}
$env:ALLOWED_REPO = 's1len7/silent_sdk'
$env:ALLOWED_REFS = 'refs/heads/main'
Remove-Item Env:SAFE_PULL_APPLY -ErrorAction SilentlyContinue

$py = (Get-Command py).Source
$receiver = Join-Path $root 'tools\silent-hub\safe_pull_receiver.py'
$receiverArgs = @('-3', '-u', $receiver, '--host', '0.0.0.0', '--port', '8788', '--repo', $root)
if ($Apply) { $receiverArgs += '--apply' }
Invoke-LogRotation -FullPath $logFull
& $py @receiverArgs 2>&1 | ForEach-Object { Write-ReceiverLogLine ([string]$_) }
exit $LASTEXITCODE
