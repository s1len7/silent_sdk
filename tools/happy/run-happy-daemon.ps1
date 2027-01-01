# Start Happy daemon with FreeLLMAPI environment so phone sessions use the API.
$ErrorActionPreference = 'Stop'
$repo = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$envFile = Join-Path $repo '.env'
. (Join-Path $repo 'tools\silent-log\silent-log.ps1')
if (Test-Path $envFile) {
    foreach ($line in Get-Content $envFile) {
        if ($line -match '^FREELLMAPI_BASE_URL=(.+)$') { $env:ANTHROPIC_BASE_URL = $Matches[1].Trim() }
    }
    . (Join-Path $repo 'devices\_shared\lib-sdk-prefix.ps1')
    if ($env:ANTHROPIC_BASE_URL -and $env:ANTHROPIC_BASE_URL.Contains('<synology>')) {
        $env:ANTHROPIC_BASE_URL = $env:ANTHROPIC_BASE_URL.Replace('<synology>', (Get-SdkPrefix $repo.Path))
    }
}
$getSecret = Join-Path $repo 'tools\bw-session\Get-SilentSecret.ps1'
if (Test-Path $getSecret) {
    . $getSecret
    $env:ANTHROPIC_AUTH_TOKEN = Get-SilentSecret -Name 'FREELLMAPI_AUTH_TOKEN'
}
Write-LogConsole 'happy' 'starting happy daemon with FreeLLMAPI env'
# 로그는 공용 상한(1 MB × 3개 보관 · 회전본 14일 삭제)으로 회전한다 (silent-log Write-LogfmtFile).
$log = Join-Path $PSScriptRoot 'happy.log'
happy daemon start 2>&1 | ForEach-Object { Write-LogfmtFile $log 'info' ([string]$_) @{ module = 'happy' } }
