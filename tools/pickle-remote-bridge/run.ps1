# Token is loaded via env -> Bitwarden CLI (bw-session).
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')
. (Join-Path $repoRoot 'tools\bw-session\Get-SilentSecret.ps1')

$token = Get-SilentSecret -Name 'REMOTE_BRIDGE_TOKEN'
if (-not $token) {
    Write-LogConsole 'pickle-remote-bridge' 'ERROR: REMOTE_BRIDGE_TOKEN not found (env, Bitwarden bw-session).'
    throw 'REMOTE_BRIDGE_TOKEN not found (env, Bitwarden bw-session).'
}
$env:REMOTE_BRIDGE_TOKEN = $token

Set-Location $PSScriptRoot
$candidates = @(
    (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'),
    (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'),
    (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe')
)
$python = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $python) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source -notlike '*\WindowsApps\*') {
        $python = $cmd.Source
    }
}
if (-not $python) {
    $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        Write-LogConsole 'pickle-remote-bridge' 'starting server.py via py -3'
        & $pyLauncher.Source -3 server.py
        exit $LASTEXITCODE
    }
    Write-LogConsole 'pickle-remote-bridge' 'ERROR: real Python executable not found'
    throw 'Real Python executable not found (checked LOCALAPPDATA Python311-313, PATH non-WindowsApps, and py -3).'
}
Write-LogConsole 'pickle-remote-bridge' "starting server.py via $python"
& $python server.py
