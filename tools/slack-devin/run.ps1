# Starts Devin CLI Slack Socket Mode bridge.
# Tokens are loaded via env -> Bitwarden CLI (bw-session) -> silent_sdk .env.
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$envFile = Join-Path $repoRoot '.env'
. (Join-Path $repoRoot 'tools\bw-session\Get-SilentSecret.ps1')

$bot = Get-SilentSecret -Name 'DEVIN_SLACK_BOT_TOKEN' -EnvPath $envFile
$app = Get-SilentSecret -Name 'DEVIN_SLACK_APP_TOKEN' -EnvPath $envFile
if (-not $bot -or -not $app) {
    Write-Error 'DEVIN_SLACK_BOT_TOKEN or DEVIN_SLACK_APP_TOKEN missing (env, Bitwarden, or silent_sdk .env)'
    exit 1
}

$env:DEVIN_SLACK_BOT_TOKEN = $bot
$env:DEVIN_SLACK_APP_TOKEN = $app

$bridge = Join-Path $PSScriptRoot 'bridge.mjs'
& node $bridge
