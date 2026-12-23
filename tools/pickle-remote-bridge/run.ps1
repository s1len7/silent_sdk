# Token is loaded via env -> Bitwarden CLI (bw-session) -> silent_sdk .env.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$envFile = Join-Path $repoRoot '.env'
. (Join-Path $repoRoot 'tools\bw-session\Get-SilentSecret.ps1')

$token = Get-SilentSecret -Name 'REMOTE_BRIDGE_TOKEN' -EnvPath $envFile
if (-not $token) {
    throw 'REMOTE_BRIDGE_TOKEN not found (env, Bitwarden bw-session, or .env).'
}
$env:REMOTE_BRIDGE_TOKEN = $token

Set-Location $PSScriptRoot
$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $python) {
    $python = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
}
if (-not (Test-Path -LiteralPath $python)) {
    throw 'Python executable not found (PATH or LOCALAPPDATA).'
}
& $python server.py
