# slack-history helper: read recent Slack channel/thread history for Cline_Bot context
# Usage:
#   . "tools/silent-hub/agent-bridge/slack/slack-history.ps1"
#   Get-SlackHistory -Channel C0CU80HNZC5 -Limit 20
#   Get-SlackHistory -Channel C0CU80HNZC5 -ThreadTs "1752291590.123456" -Limit 20
#
# Loads CLINE_SLACK_BOT_TOKEN via env -> Bitwarden CLI (bw-session) -> silent_sdk .env.
#   conversations.history   -> channel recent messages
#   conversations.replies   -> thread replies (when -ThreadTs given)
#
# Notes:
#   - Secret values are never printed to console or logs.
#   - Bot messages and <!everyone> mentions can be filtered out with -ExcludeBot -ExcludeEveryone.
#   - PowerShell 5.1 compatible (Windows desktop).

param()
$script:SlackApiBase = "https://slack.com/api"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
. (Join-Path $repoRoot 'tools\bw-session\Get-SilentSecret.ps1')

function Get-SlackBotToken {
    $envPath = Join-Path -Path $repoRoot -ChildPath ".env"
    $token = Get-SilentSecret -Name "CLINE_SLACK_BOT_TOKEN" -EnvPath $envPath
    if (-not $token) {
        throw "slack-history: CLINE_SLACK_BOT_TOKEN not found (env, Bitwarden, or .env)"
    }
    return $token
}

function Get-SlackHistory {
    param(
        [Parameter(Mandatory = $true)][string]$Channel,
        [Parameter(Mandatory = $false)][string]$ThreadTs,
        [Parameter(Mandatory = $false)][int]$Limit = 20,
        [Parameter(Mandatory = $false)][switch]$ExcludeBot,
        [Parameter(Mandatory = $false)][switch]$ExcludeEveryone
    )

    $token = Get-SlackBotToken
    $headers = @{ Authorization = "Bearer $token" }

    if ($ThreadTs) {
        $url = "$script:SlackApiBase/conversations.replies?channel=$Channel&ts=$ThreadTs&limit=$Limit"
    } else {
        $url = "$script:SlackApiBase/conversations.history?channel=$Channel&limit=$Limit"
    }

    try {
        $resp = Invoke-RestMethod -Method Get -Uri $url -Headers $headers -ErrorAction Stop -TimeoutSec 30
    } catch {
        throw "slack-history: Slack API call failed: $($_.Exception.Message)"
    }

    if (-not $resp.ok) {
        throw "slack-history: Slack API returned error: $($resp.error)"
    }

    $messages = @($resp.messages)
    if ($ExcludeBot) {
        $messages = $messages | Where-Object { -not $_.bot_id }
    }
    if ($ExcludeEveryone) {
        $messages = $messages | Where-Object { $_.text -notmatch "<!everyone>" }
    }

    # Newest first: Slack returns newest first already; keep that order.
    $messages | Select-Object -First $Limit | ForEach-Object {
        # Slack ts is Unix epoch seconds (sec.usec). Convert via DateTimeOffset.FromUnixTimeSeconds.
        $sec = [int64]($_.ts.Split('.')[0])
        $ts = [DateTimeOffset]::FromUnixTimeSeconds($sec).LocalDateTime
        [pscustomobject]@{
            ts        = $_.ts
            user      = $_.user
            bot_id    = $_.bot_id
            text      = $_.text
            thread_ts = $_.thread_ts
            time      = $ts.ToString("yyyy-MM-dd HH:mm:ss")
        }
    }
}

# dot-sourcing defines functions without Export-ModuleMember
