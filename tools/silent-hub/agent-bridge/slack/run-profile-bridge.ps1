# Starts slack-relay in one bot profile, logging to tmp.
# Usage: run-profile-bridge.ps1 -BotProfile <profile>
# Tokens are loaded by run.ps1 (env -> Bitwarden -> .env / relay config).
# On failure: writes tmp\slack-relay-<profile>-error.log, the console log, and the
# silent-hub error store (tmp\hub-errors.json) — no popup/form — so a dead bridge
# never fails silently and the TUI status screen shows the same record.
param([Parameter(Mandatory = $true)][string]$BotProfile)
$ErrorActionPreference = 'Stop'
$OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
try {
    $repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
    . (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')
    Set-Location $repoRoot
    Write-LogConsole 'slack' "starting slack-relay profile=$BotProfile"
    $relayLog = Join-Path $repoRoot "tmp\slack-relay-$BotProfile.log"
    & (Join-Path $PSScriptRoot 'run.ps1') -BotProfile $BotProfile 2>&1 | ForEach-Object { Write-LogfmtFile $relayLog 'info' ([string]$_) @{ module = 'slack'; profile = $BotProfile } }
    if ($LASTEXITCODE -ne 0) { throw "run.ps1 exited with code $LASTEXITCODE" }
} catch {
    $msg = "[slack@agent-bridge] start failed (profile=$BotProfile): $($_.Exception.Message)"
    try {
        $errLog = Join-Path ([Environment]::GetFolderPath('UserProfile')) "silent_sdk\tmp\slack-relay-$BotProfile-error.log"
        Write-LogfmtFile $errLog 'error' $msg @{ module = 'slack'; profile = $BotProfile }
    } catch { Write-Verbose $_.Exception.Message }
    Write-LogConsole 'slack' "ERROR $msg"
    # 팝업(오류 창) 없이 로그와 오류 정본(tmp\hub-errors.json)에만 남긴다 — TUI 상태 화면이 같은 기록을 읽는다.
    try {
        . (Join-Path $repoRoot 'tools\silent-hub\hub-errors.ps1')
        Write-HubError -Source "bridge:slack:$BotProfile" -Message $msg -RepoRoot $repoRoot
    } catch { $null = $_ }
    exit 1
}
