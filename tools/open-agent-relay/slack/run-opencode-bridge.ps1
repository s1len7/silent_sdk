# Starts slack-relay in OpenCode dedicated-bot profile, logging to tmp.
# Tokens are loaded by run.ps1 (env -> Bitwarden -> .env / relay config).
$ErrorActionPreference = 'Continue'
$OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
Set-Location $repoRoot
& (Join-Path $PSScriptRoot 'run.ps1') -BotProfile opencode *>> (Join-Path $repoRoot 'tmp\slack-relay-opencode.log')
