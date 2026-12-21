# Restarts the Slack Cline connection so a new session starts (compact).
# Optionally records a summary that the new session reads first via .clinerules.
# Restart needs the same options the connector started with, so the Slack
# tokens are read from silent_sdk .env and passed via environment variables.
[CmdletBinding()]
param(
    [string]$Summary,
    [switch]$Auto,
    [int]$ThresholdTokens = 200000
)
$ErrorActionPreference = 'Stop'
$repo = "$HOME\silent_sdk"
$stateFile = Join-Path $repo 'tools\slack-cline\compact-state.json'
$summaryFile = Join-Path $repo '.clinerules\compact-summary.md'
$envFile = Join-Path $repo '.env'

[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$OutputEncoding = [Console]::OutputEncoding
$history = & cline.cmd history --json --limit 1 2>$null | Out-String
$sessionId = $null
$count = 0
try {
    $newest = ($history | ConvertFrom-Json)[0]
    $sessionId = [string]$newest.sessionId
    $count = [int]$newest.metadata.usage.inputTokens
} catch { $count = 0 }
if ($Auto) {
    if ($count -lt $ThresholdTokens) {
        Write-Output "compact skip: inputTokens=$count threshold=$ThresholdTokens"
        exit 0
    }
    # A restart does not create a new session until the next message, so the
    # newest session can still be the one already compacted. Skip that one.
    if ($sessionId -and (Test-Path -LiteralPath $stateFile -PathType Leaf)) {
        try {
            $state = Get-Content -LiteralPath $stateFile -Raw -Encoding UTF8 | ConvertFrom-Json
            if ([string]$state.sessionId -eq $sessionId) {
                Write-Output "compact skip: session already compacted sessionId=$sessionId"
                exit 0
            }
        } catch { Write-Verbose "compact state unreadable: $($_.Exception.Message)" }
    }
    Write-Output "compact auto: inputTokens=$count threshold=$ThresholdTokens"
}

if ($Summary) {
    $dir = Split-Path $summaryFile
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
    $stamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
    Set-Content -Path $summaryFile -Value "# Compact summary ($stamp)`n`n$Summary" -Encoding UTF8
    Write-Output "summary written: $summaryFile"
}

# Load the Slack tokens from .env into this process environment, the same
# way tools/slack-cline/run.ps1 starts the connector. Without them the
# restart fails because cline needs the original connect options again.
if (-not (Test-Path -LiteralPath $envFile -PathType Leaf)) {
    throw "silent_sdk .env is missing: $envFile"
}
$values = @{}
foreach ($line in Get-Content -LiteralPath $envFile -Encoding UTF8) {
    if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') { $values[$Matches[1]] = $Matches[2].Trim() }
}
$env:CLINE_SLACK_BOT_TOKEN = $values['CLINE_SLACK_BOT_TOKEN']
$env:CLINE_SLACK_APP_TOKEN = $values['CLINE_SLACK_APP_TOKEN']
$env:SLACK_BOT_TOKEN = $env:CLINE_SLACK_BOT_TOKEN
$env:SLACK_APP_TOKEN = $env:CLINE_SLACK_APP_TOKEN
if (-not $env:CLINE_SLACK_BOT_TOKEN -or -not $env:CLINE_SLACK_APP_TOKEN) {
    throw 'CLINE_SLACK_BOT_TOKEN or CLINE_SLACK_APP_TOKEN missing in silent_sdk .env'
}

& cline.cmd connect --restart slack --bot-token $env:CLINE_SLACK_BOT_TOKEN --app-token $env:CLINE_SLACK_APP_TOKEN --user-name cline_bot --cwd $repo
if ($LASTEXITCODE -ne 0) { throw "cline connect --restart failed: $LASTEXITCODE" }
@{ lastCompact = (Get-Date -Format 'o'); auto = [bool]$Auto; sessionId = $sessionId } | ConvertTo-Json | Set-Content -Path $stateFile -Encoding UTF8
Write-Output 'compact done: Slack Cline connection restarted'
