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
