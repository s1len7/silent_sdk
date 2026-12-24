# Starts agentpeerchat in Hermes dedicated-agent profile, logging to tmp.
# Tokens are loaded by run.ps1 (env -> Bitwarden -> .env / relay config).
$ErrorActionPreference = 'Continue'
$OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
Set-Location $repoRoot
& (Join-Path $PSScriptRoot 'run.ps1') -BotProfile hermes *>> (Join-Path $repoRoot 'tmp\agentpeerchat-hermes.log')