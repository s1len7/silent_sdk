# Start Happy daemon with FreeLLMAPI environment so phone sessions use the API.
$ErrorActionPreference = 'Stop'
$repo = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$envFile = Join-Path $repo '.env'
if (Test-Path $envFile) {
    foreach ($line in Get-Content $envFile) {
        if ($line -match '^FREELLMAPI_BASE_URL=(.+)$') { $env:ANTHROPIC_BASE_URL = $Matches[1].Trim() }
    }
}
$getSecret = Join-Path $repo 'tools\bw-session\Get-SilentSecret.ps1'
if (Test-Path $getSecret) {
    . $getSecret
    $env:ANTHROPIC_AUTH_TOKEN = Get-SilentSecret -Name 'FREELLMAPI_AUTH_TOKEN'
}
happy daemon start
