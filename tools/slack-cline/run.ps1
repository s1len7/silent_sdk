# Starts Cline CLI Slack Socket Mode connection using tokens from silent_sdk .env.
$ErrorActionPreference = 'Stop'
$envFile = "$HOME\silent_sdk\.env"
$values = @{}
foreach ($line in Get-Content -LiteralPath $envFile -Encoding UTF8) {
    if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') { $values[$Matches[1]] = $Matches[2].Trim() }
}
$bot = $values['CLINE_SLACK_BOT_TOKEN']
$app = $values['CLINE_SLACK_APP_TOKEN']
if (-not $bot -or -not $app) { Write-Error 'CLINE_SLACK_BOT_TOKEN or CLINE_SLACK_APP_TOKEN missing in silent_sdk .env'; exit 1 }
& cline.cmd connect slack --bot-token $bot --app-token $app --user-name cline_bot --cwd "$HOME\silent_sdk"
