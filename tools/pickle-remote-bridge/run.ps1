# Token is loaded via env -> Bitwarden CLI (bw-session).
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
. (Join-Path $repoRoot 'tools\bw-session\Get-SilentSecret.ps1')

$token = Get-SilentSecret -Name 'REMOTE_BRIDGE_TOKEN'
if (-not $token) {
    throw 'REMOTE_BRIDGE_TOKEN not found (env, Bitwarden bw-session).'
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
