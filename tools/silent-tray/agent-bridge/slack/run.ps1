# Starts unified OpenAgentRelay Slack Socket Mode bridge (slack-relay).
# Optional -BotProfile <name> loads <NAME>_SLACK_BOT_TOKEN / <NAME>_SLACK_APP_TOKEN
# and runs bridge.mjs with --profile <name> (e.g. .\run.ps1 -BotProfile cline).
# Optional -BotProfiles 'relay,cline' loads every listed profile's tokens and runs
# one bridge.mjs process in multi-bot mode (--profiles relay,cline).
# Secrets are loaded via env -> Bitwarden CLI (bw-session) -> silent_sdk .env.
param(
    [string]$BotProfile = 'RELAY',
    [string]$BotProfiles = ''
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
$envFile = Join-Path $repoRoot '.env'
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')
. (Join-Path $repoRoot 'tools\bw-session\Get-SilentSecret.ps1')

$profileNames = @()
if ($BotProfiles.Trim()) {
    $profileNames = @($BotProfiles.Split(',') | ForEach-Object { $_.Trim().ToLower() } | Where-Object { $_ } | Select-Object -Unique)
}
if ($profileNames.Count -eq 0) {
    $profileClean = ($BotProfile.Trim())
    if (-not $profileClean) { $profileClean = 'RELAY' }
    $profileNames = @($profileClean.ToLower())
}

foreach ($profileName in $profileNames) {
    $prefix = ($profileName.ToUpper() -replace '[^A-Z0-9_]', '_')
    $botKey = "${prefix}_SLACK_BOT_TOKEN"
    $appKey = "${prefix}_SLACK_APP_TOKEN"
    $bot = Get-SilentSecret -Name $botKey -EnvPath $envFile
    $app = Get-SilentSecret -Name $appKey -EnvPath $envFile
    if (-not $bot -or -not $app) {
        Write-LogConsole 'slack' "ERROR $botKey or $appKey missing (env, Bitwarden, or silent_sdk .env)"
        exit 1
    }
    Set-Item -Path "Env:$botKey" -Value $bot
    Set-Item -Path "Env:$appKey" -Value $app
}
$relayToken = Get-SilentSecret -Name 'OPEN_AGENT_RELAY_TOKEN' -EnvPath $envFile
$relayUrl = Get-SilentSecret -Name 'OPEN_AGENT_RELAY_URL' -EnvPath $envFile
if (-not $relayToken -or -not $relayUrl) {
    # Fall back to the relay server's own config (token lives there; not printed).
    $relayCfgPath = Join-Path $repoRoot 'tools\silent-tray\agent-bridge\config.json'
    if (Test-Path -LiteralPath $relayCfgPath) {
        $relayCfg = Get-Content -LiteralPath $relayCfgPath -Raw | ConvertFrom-Json
        if (-not $relayToken) { $relayToken = $relayCfg.token }
        if (-not $relayUrl) { $relayUrl = "http://127.0.0.1:$($relayCfg.port)" }
    }
}
if (-not $relayToken) {
    Write-LogConsole 'slack' 'ERROR OPEN_AGENT_RELAY_TOKEN/URL missing (env, Bitwarden, silent_sdk .env, or agent-bridge config.json)'
    exit 1
}

$env:OPEN_AGENT_RELAY_URL = $relayUrl
$env:OPEN_AGENT_RELAY_TOKEN = $relayToken

$bridge = Join-Path $PSScriptRoot 'bridge.mjs'
Write-LogConsole 'slack' "starting slack-relay profiles=$($profileNames -join ',')"
if ($profileNames.Count -gt 1) {
    & node $bridge --profiles ($profileNames -join ',')
} elseif ($profileNames[0] -eq 'relay') {
    & node $bridge
} else {
    & node $bridge --profile $profileNames[0]
}
