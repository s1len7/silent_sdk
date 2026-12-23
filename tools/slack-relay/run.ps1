# Starts unified OpenAgentRelay Slack Socket Mode bridge (slack-relay).
# Optional -BotProfile <name> loads <NAME>_SLACK_BOT_TOKEN / <NAME>_SLACK_APP_TOKEN
# and runs bridge.mjs with --profile <name> (e.g. .\run.ps1 -BotProfile cline).
# Secrets are loaded via env -> Bitwarden CLI (bw-session) -> silent_sdk .env.
param(
    [string]$BotProfile = 'RELAY'
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$envFile = Join-Path $repoRoot '.env'
. (Join-Path $repoRoot 'tools\bw-session\Get-SilentSecret.ps1')

$profileClean = ($BotProfile.Trim())
if (-not $profileClean) { $profileClean = 'RELAY' }
$prefix = ($profileClean.ToUpper() -replace '[^A-Z0-9_]', '_')
$botKey = "${prefix}_SLACK_BOT_TOKEN"
$appKey = "${prefix}_SLACK_APP_TOKEN"

$bot = Get-SilentSecret -Name $botKey -EnvPath $envFile
$app = Get-SilentSecret -Name $appKey -EnvPath $envFile
$relayToken = Get-SilentSecret -Name 'OPEN_AGENT_RELAY_TOKEN' -EnvPath $envFile
if (-not $bot -or -not $app) {
    Write-Error "$botKey or $appKey missing (env, Bitwarden, or silent_sdk .env)"
    exit 1
}
if (-not $relayToken) {
    Write-Error 'OPEN_AGENT_RELAY_TOKEN missing (env, Bitwarden, or silent_sdk .env)'
    exit 1
}

Set-Item -Path "Env:$botKey" -Value $bot
Set-Item -Path "Env:$appKey" -Value $app
$env:OPEN_AGENT_RELAY_TOKEN = $relayToken

$bridge = Join-Path $PSScriptRoot 'bridge.mjs'
if ($prefix -eq 'RELAY') {
    & node $bridge
} else {
    & node $bridge --profile $profileClean.ToLower()
}
