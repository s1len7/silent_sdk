# slack-history helper: read recent Slack channel/thread history for Cline_Bot context
# Usage:
#   . "tools/slack-history.ps1"
#   Get-SlackHistory -Channel C0CU80HNZC5 -Limit 20
#   Get-SlackHistory -Channel C0CU80HNZC5 -ThreadTs "1752291590.123456" -Limit 20
#
# Reads CLINE_SLACK_BOT_TOKEN from .env (repo root) and calls Slack API:
#   conversations.history   -> channel recent messages
#   conversations.replies   -> thread replies (when -ThreadTs given)
#
# Notes:
#   - Secret values are never printed to console or logs.
#   - Bot messages and <!everyone> mentions can be filtered out with -ExcludeBot -ExcludeEveryone.
#   - PowerShell 5.1 compatible (Windows desktop).
# ASCII only on purpose: Windows PowerShell 5.1 reads a UTF-8 .ps1 without BOM as ANSI.

param()
$script:SlackApiBase = "https://slack.com/api"

function Get-DotEnvMap {
    param([Parameter(Mandatory = $true)][string]$Path)

    if (-not (Test-Path -LiteralPath $Path)) {
        throw "slack-history: .env not found: $Path"
    }

    $map = @{}
    foreach ($raw in Get-Content -LiteralPath $Path) {
        $line = $raw.Trim()
        if ($line -eq '' -or $line.StartsWith('#')) { continue }
        if ($line -match '^export\s+') { $line = $line -replace '^export\s+', '' }

        $ix = $line.IndexOf('=')
        if ($ix -lt 1) { continue }

        $key = $line.Substring(0, $ix).Trim()
        $val = $line.Substring($ix + 1).Trim()
        if ($val.Length -ge 2) {
            $first = $val[0]
            $last = $val[$val.Length - 1]
            if (($first -eq '"' -and $last -eq '"') -or ($first -eq "'" -and $last -eq "'")) {
                $val = $val.Substring(1, $val.Length - 2)
            }
        }
        $map[$key] = $val
    }
    return $map
}

function Get-SlackBotToken {
    $envPath = Join-Path -Path $PSScriptRoot -ChildPath "..\.env"
    $resolved = Resolve-Path -LiteralPath $envPath -ErrorAction SilentlyContinue
    if (-not $resolved) {
        throw "slack-history: .env not found at $envPath"
    }

    $map = Get-DotEnvMap -Path $resolved
    if (-not $map.ContainsKey("CLINE_SLACK_BOT_TOKEN")) {
        throw "slack-history: CLINE_SLACK_BOT_TOKEN not found in .env"
    }
    return $map["CLINE_SLACK_BOT_TOKEN"]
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
        $resp = Invoke-RestMethod -Method Get -Uri $url -Headers $headers -ErrorAction Stop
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
        # Slack ts는 유닉스 epoch 초(초.마이크로초). DateTimeOffset.FromUnixTimeSeconds로 변환해야 연도가 맞음.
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

# dot-sourcing 시 함수 정의만으로 사용 가능 (Export-ModuleMember 불필요)