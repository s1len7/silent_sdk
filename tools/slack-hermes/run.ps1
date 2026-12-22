# Starts the Hermes gateway with Slack tokens mapped to SLACK_BOT_TOKEN / SLACK_APP_TOKEN.
# Tokens are loaded via env -> Bitwarden CLI (bw-session) -> silent_sdk .env.
# Non-secret channel settings (AGENT_SLACK_ALLOWED_CHANNEL) are read from silent_sdk .env when present.
$ErrorActionPreference = 'Stop'

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$envFile = Join-Path $repoRoot '.env'
. (Join-Path $repoRoot 'tools\bw-session\Get-SilentSecret.ps1')

$values = Get-SilentDotEnvMap -Path $envFile
$bot = Get-SilentSecret -Name 'HERMES_SLACK_BOT_TOKEN' -EnvPath $envFile
$app = Get-SilentSecret -Name 'HERMES_SLACK_APP_TOKEN' -EnvPath $envFile
if (-not $bot -or -not $app) {
    Write-Error 'HERMES_SLACK_BOT_TOKEN or HERMES_SLACK_APP_TOKEN missing (env, Bitwarden, or silent_sdk .env)'
    exit 1
}
$env:SLACK_BOT_TOKEN = $bot
$env:SLACK_APP_TOKEN = $app

# Hermes가 멘션/DM을 받을 사용자 제한.
# .env의 HERMES_SLACK_ALLOWED_USERS를 우선 사용하고, 비어 있으면 채널 멤버를 동적 조회해
# 봇·owner/admin만 허용(A-rule). API 실패 시 시작을 중단(fail closed)하며
# 하드코딩 fallback은 두지 않습니다.
$allowedUsersScript = Join-Path $repoRoot 'tools\slack-common\Get-SlackAllowedUsers.ps1'
if (-not (Test-Path -LiteralPath $allowedUsersScript -PathType Leaf)) {
    Write-Error "Allowed users script not found: $allowedUsersScript"
    exit 1
}
$channelSpec = $values['AGENT_SLACK_ALLOWED_CHANNEL']
if ([string]::IsNullOrWhiteSpace($channelSpec)) { $channelSpec = $values['HERMES_SLACK_ALLOWED_CHANNEL'] }
$allowed = & $allowedUsersScript -ChannelId $channelSpec
if (-not $allowed) {
    Write-Error 'Get-SlackAllowedUsers returned no allowed users.'
    exit 1
}
$env:SLACK_ALLOWED_USERS = $allowed

# Hermes adapter drops all bot posts unless allow_bots is set (default none).
# A-rule allows bots, so admit bot messages that @mention Hermes; the
# SLACK_ALLOWED_USERS list above still gates which senders are authorized.
$env:SLACK_ALLOW_BOTS = 'mentions'

# Hermes loads %LOCALAPPDATA%\hermes\.env with override, so an empty
# SLACK_BOT_TOKEN= line there would wipe the mapped values above.
# Remove empty assignments only; non-empty lines are left untouched.
$hermesEnv = Join-Path $env:LOCALAPPDATA 'hermes\.env'
if (Test-Path -LiteralPath $hermesEnv -PathType Leaf) {
    $lines = [IO.File]::ReadAllLines($hermesEnv)
    $kept = @($lines | Where-Object { $_ -notmatch '^\s*SLACK_(BOT|APP)_TOKEN\s*=\s*$' })
    if ($kept.Count -ne $lines.Count) {
        [IO.File]::WriteAllLines($hermesEnv, $kept, (New-Object Text.UTF8Encoding($false)))
    }
}

# Hand off to the launcher Hermes itself maintains; it sets HERMES_HOME and
# the Python path, and the child inherits the SLACK_* variables set above.
$launcher = Join-Path $env:LOCALAPPDATA 'hermes\gateway-service\Hermes_Gateway.vbs'
if (-not (Test-Path -LiteralPath $launcher -PathType Leaf)) {
    Write-Error "Hermes gateway launcher not found: $launcher"
    exit 1
}
& wscript.exe $launcher
exit $LASTEXITCODE
