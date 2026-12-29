[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
try {
    if (-not $env:RELAY_TOKEN) {
        $oarConfig = Join-Path (Split-Path -Parent $here) 'config.json'
        if (Test-Path -LiteralPath $oarConfig) {
            $oarRaw = Get-Content -LiteralPath $oarConfig -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($oarRaw.token) { $env:RELAY_TOKEN = $oarRaw.token }
        }
    }
    # Native stderr must not become a terminating error under Stop (PS 5.1).
    $ErrorActionPreference = 'Continue'
    & py -3 (Join-Path $here 'bridge.py') *>> (Join-Path $here 'bridge.log')  # silent-log-exception: bridge stdout/stderr redirect, not a logfmt record
    $code = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($code -ne 0) { throw "bridge.py exited with code $code" }
} catch {
    $msg = "[reason@agent-bridge] start failed: $($_.Exception.Message)"
    "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $msg" | Out-File -FilePath (Join-Path $here 'bridge-error.log') -Append -Encoding utf8  # silent-log-exception: bridge stdout/stderr redirect, not a logfmt record
    try { . (Join-Path ([Environment]::GetFolderPath('UserProfile')) 'silent_sdk\tools\silent-log\show-silent-error.ps1'); Show-SilentError -Title 'reason@agent-bridge' -Message $msg -Source 'tools/silent-tray/agent-bridge/reason/run.ps1' -RestartCommand '& "C:\Users\silent\silent_sdk\tools\silent-tray\agent-bridge\reason\run.ps1"' } catch { Write-Host $msg }
    exit 1
}
