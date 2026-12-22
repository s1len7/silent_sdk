# Starts unified OpenAgentRelay Slack Socket Mode bridge (slack-relay).
# Secrets are loaded via env -> Bitwarden CLI (bw-session) -> silent_sdk .env.
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$envFile = Join-Path $repoRoot '.env'
. (Join-Path $repoRoot 'tools\bw-session\Get-SilentSecret.ps1')

$bot = Get-SilentSecret -Name 'RELAY_SLACK_BOT_TOKEN' -EnvPath $envFile
$app = Get-SilentSecret -Name 'RELAY_SLACK_APP_TOKEN' -EnvPath $envFile
$relayToken = Get-SilentSecret -Name 'OPEN_AGENT_RELAY_TOKEN' -EnvPath $envFile
if (-not $bot -or -not $app) {
    Write-Error 'RELAY_SLACK_BOT_TOKEN or RELAY_SLACK_APP_TOKEN missing (env, Bitwarden, or silent_sdk .env)'
    exit 1
}
if (-not $relayToken) {
    Write-Error 'OPEN_AGENT_RELAY_TOKEN missing (env, Bitwarden, or silent_sdk .env)'
    exit 1
}

$env:RELAY_SLACK_BOT_TOKEN = $bot
$env:RELAY_SLACK_APP_TOKEN = $app
$env:OPEN_AGENT_RELAY_TOKEN = $relayToken

$bridge = Join-Path $PSScriptRoot 'bridge.mjs'
& node $bridge
