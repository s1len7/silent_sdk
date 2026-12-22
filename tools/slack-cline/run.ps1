# Starts Cline CLI Slack Socket Mode connection.
# Tokens are loaded via env -> Bitwarden CLI (bw-session) -> silent_sdk .env.
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$envFile = Join-Path $repoRoot '.env'
. (Join-Path $repoRoot 'tools\bw-session\Get-SilentSecret.ps1')

$bot = Get-SilentSecret -Name 'CLINE_SLACK_BOT_TOKEN' -EnvPath $envFile
$app = Get-SilentSecret -Name 'CLINE_SLACK_APP_TOKEN' -EnvPath $envFile
if (-not $bot -or -not $app) {
    Write-Error 'CLINE_SLACK_BOT_TOKEN or CLINE_SLACK_APP_TOKEN missing (env, Bitwarden, or silent_sdk .env)'
    exit 1
}
$env:CLINE_SLACK_BOT_TOKEN = $bot
$env:CLINE_SLACK_APP_TOKEN = $app
& cline.cmd connect slack --bot-token $bot --app-token $app --user-name cline_bot --cwd $repoRoot
