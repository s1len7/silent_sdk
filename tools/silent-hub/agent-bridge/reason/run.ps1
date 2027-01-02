[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$repoRoot = (Resolve-Path (Join-Path $here '..\..\..\..')).Path
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')
. (Join-Path $repoRoot 'tools\shared\lib-python.ps1')
$logDir = Join-Path $repoRoot 'tmp\logs'
if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Force -Path $logDir | Out-Null }
$bridgeLog = Join-Path $logDir 'reason-bridge.log'
$errorLog = Join-Path $logDir 'reason-bridge-error.log'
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
    $python = Resolve-PythonExe
    if (-not $python) { throw 'Python executable not found (checked .venv, installed Python, py -3, python3/python on PATH without WindowsApps).' }
    $pyExe = $python.Exe
    $pyArgs = @($python.Args)
    & $pyExe @pyArgs (Join-Path $here 'bridge.py') 2>&1 | ForEach-Object { Write-LogfmtFile $bridgeLog 'info' ([string]$_) @{ module = 'reason-bridge' } }
    $code = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($code -ne 0) { throw "bridge.py exited with code $code" }
} catch {
    $msg = "[reason@agent-bridge] start failed: $($_.Exception.Message)"
    Write-LogfmtFile $errorLog 'error' $msg @{ module = 'reason-bridge' }
    Write-LogConsole 'silent-hub' "ERROR $msg"
    # 팝업(오류 창) 없이 로그와 오류 정본(tmp\hub-errors.json)에만 남긴다 — TUI 상태 화면이 같은 기록을 읽는다.
    try {
        . (Join-Path $repoRoot 'tools\silent-hub\hub-errors.ps1')
        Write-HubError -Source 'bridge:reason' -Message $msg -RepoRoot $repoRoot
    } catch { $null = $_ }
    exit 1
}
