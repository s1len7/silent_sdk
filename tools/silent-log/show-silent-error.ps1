# 오류를 로그에 남기고 트레이 풍선 알림 큐에 넣는다 (포커스 탈취 창 금지).
# 트레이가 큐(tmp/tray-notice-queue.jsonl)를 읽어 정본 Show-TrayNotice로 표시한다.
# 사용: . show-silent-error.ps1; Show-SilentError -Title 'reason@agent-bridge' -Message $msg -Source 'tools/.../run.ps1'
# RestartCommand는 기존 호출 호환용으로만 받고 실행하지 않는다.
function Show-SilentError {
    param(
        [Parameter(Mandatory = $true)][string]$Title,
        [Parameter(Mandatory = $true)][string]$Message,
        [string]$Source = '',
        [string]$RestartCommand = ''
    )
    $null = $RestartCommand
    $stamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
    $body = "[$Title] $stamp`n$Message"
    if ($Source) { $body += "`n출처: $Source" }
    try {
        $repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
        $null = . (Join-Path $PSScriptRoot 'silent-log.ps1')
        $logPath = Join-Path $repoRoot 'tmp\logs\silent-error.log'
        $null = Write-LogfmtFile $logPath 'error' 'silent-error' @{
            title = $Title
            source = $Source
            error = ($Message -replace '[\r\n]+', ' ')
        }
        $queuePath = Join-Path $repoRoot 'tmp\tray-notice-queue.jsonl'
        New-Item -ItemType Directory -Force (Split-Path $queuePath) | Out-Null
        $notice = @{
            title = $Title
            text  = "[$Title] " + ($Message -replace '[\r\n]+', ' ')
            level = 'Error'
        } | ConvertTo-Json -Compress
        [System.IO.File]::AppendAllText($queuePath, $notice + "`n",
            (New-Object System.Text.UTF8Encoding($false)))
    } catch {
        Write-Host $body
    }
}
