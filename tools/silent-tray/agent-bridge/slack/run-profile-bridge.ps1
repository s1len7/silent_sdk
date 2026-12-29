# Starts slack-relay in one bot profile, logging to tmp.
# Usage: run-profile-bridge.ps1 -BotProfile <profile>
# Tokens are loaded by run.ps1 (env -> Bitwarden -> .env / relay config).
# On failure: writes tmp\slack-relay-<profile>-error.log and shows a message box,
# so a dead bridge never fails silently.
param([Parameter(Mandatory = $true)][string]$BotProfile)
$ErrorActionPreference = 'Stop'
$OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
try {
    $repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
    . (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')
    Set-Location $repoRoot
    Write-LogConsole 'slack' "starting slack-relay profile=$BotProfile"
    & (Join-Path $PSScriptRoot 'run.ps1') -BotProfile $BotProfile *>> (Join-Path $repoRoot "tmp\slack-relay-$BotProfile.log")  # silent-log-exception: bridge stdout/stderr redirect, not a logfmt record
    if ($LASTEXITCODE -ne 0) { throw "run.ps1 exited with code $LASTEXITCODE" }
} catch {
    $msg = "[slack@agent-bridge] start failed (profile=$BotProfile): $($_.Exception.Message)"
    try {
        $errLog = Join-Path ([Environment]::GetFolderPath('UserProfile')) "silent_sdk\tmp\slack-relay-$BotProfile-error.log"
        "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $msg" | Out-File -FilePath $errLog -Append -Encoding utf8  # silent-log-exception: bridge stdout/stderr redirect, not a logfmt record
    } catch { Write-Verbose $_.Exception.Message }
    try { . (Join-Path ([Environment]::GetFolderPath('UserProfile')) 'silent_sdk\tools\silent-log\show-silent-error.ps1'); Show-SilentError -Title 'slack@agent-bridge' -Message $msg -Source 'tools/silent-tray/agent-bridge/slack/run-profile-bridge.ps1' -RestartCommand '& "C:\Users\silent\silent_sdk\tools\silent-tray\agent-bridge\slack\run-profile-bridge.ps1" -BotProfile relay' } catch { Write-Host $msg }
    exit 1
}
