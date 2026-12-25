# Starts slack-relay in Freebuff dedicated-bot profile, logging to tmp.
# Tokens are loaded by run.ps1 (env -> Bitwarden -> .env / relay config).
$ErrorActionPreference = 'Continue'
$OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')
Set-Location $repoRoot
Write-LogConsole 'slack' 'starting slack-relay profile=freebuff'
& (Join-Path $PSScriptRoot 'run.ps1') -BotProfile freebuff *>> (Join-Path $repoRoot 'tmp\slack-relay-freebuff.log')
