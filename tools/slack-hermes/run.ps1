# Starts the Hermes gateway with Slack tokens mapped from silent_sdk .env.
# HERMES_SLACK_BOT_TOKEN / HERMES_SLACK_APP_TOKEN in the repo .env become
# SLACK_BOT_TOKEN / SLACK_APP_TOKEN in the gateway process environment.
# Token values stay in the repo .env only; they are never written elsewhere.
$ErrorActionPreference = 'Stop'

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$envFile = Join-Path $repoRoot '.env'
if (-not (Test-Path -LiteralPath $envFile -PathType Leaf)) {
    Write-Error "silent_sdk .env not found: $envFile"
    exit 1
}
$values = @{}
foreach ($line in Get-Content -LiteralPath $envFile) {
    if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') { $values[$Matches[1]] = $Matches[2].Trim() }
}
$bot = $values['HERMES_SLACK_BOT_TOKEN']
$app = $values['HERMES_SLACK_APP_TOKEN']
if (-not $bot -or -not $app) {
    Write-Error 'HERMES_SLACK_BOT_TOKEN or HERMES_SLACK_APP_TOKEN missing in silent_sdk .env'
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
