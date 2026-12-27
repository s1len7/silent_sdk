# Starts slack-relay in Hermes dedicated-bot profile, logging to tmp.
# Tokens are loaded by run.ps1 (env -> Bitwarden -> .env / relay config).
$ErrorActionPreference = 'Continue'
$OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')
Set-Location $repoRoot
Write-LogConsole 'slack' 'starting slack-relay profile=hermes'
& (Join-Path $PSScriptRoot 'run.ps1') -BotProfile hermes *>> (Join-Path $repoRoot 'tmp\slack-relay-hermes.log')
