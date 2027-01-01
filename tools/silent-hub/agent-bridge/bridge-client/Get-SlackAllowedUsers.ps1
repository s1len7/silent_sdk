# Returns Slack user IDs allowed to call the agent gateway.
# .env HERMES_SLACK_ALLOWED_USERS overrides dynamic lookup.
# If empty, channel members are fetched via Slack API and filtered by A-rule:
# bots and workspace owner/admin only. API failure throws (fail closed).
# Stdout: comma-separated user IDs only. Logs: Write-Information only (no stdout pollution).
# Required scopes: channels:read, groups:read, users:read
# Channel spec: passed via -ChannelId or .env AGENT_SLACK_ALLOWED_CHANNEL
# (legacy fallback: HERMES_SLACK_ALLOWED_CHANNEL). Use 'auto' to scan all
# non-archived channels the bot is a member of, or comma-separated channel IDs.
# Bot token is loaded via env -> Bitwarden CLI (bw-session) -> silent_sdk .env.

[CmdletBinding()]
param([string]$ChannelId, [string]$EnvPath = (Join-Path (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path '.env'))
$ErrorActionPreference = 'Stop'
$InformationPreference = 'Continue'
$script:EnvPath = $EnvPath
$script:SlackApiBase = 'https://slack.com/api'
. (Join-Path (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path 'tools\silent-log\silent-log.ps1')
. (Join-Path (Resolve-Path (Join-Path $PSScriptRoot '..\..\bw-session')).Path 'Get-SilentSecret.ps1')

function Get-HermesBotToken {
    $token = Get-SilentSecret -Name 'HERMES_SLACK_BOT_TOKEN' -EnvPath $script:EnvPath
    if (-not $token) { throw "Get-SlackAllowedUsers: HERMES_SLACK_BOT_TOKEN not found (env, Bitwarden, or .env)" }
    return $token
}

function Get-EnvAllowedUser {
    $map = Get-SilentDotEnvMap -Path $script:EnvPath
    if (-not $map.ContainsKey('HERMES_SLACK_ALLOWED_USERS')) { return $null }
    $val = $map['HERMES_SLACK_ALLOWED_USERS']
    if ([string]::IsNullOrWhiteSpace($val)) { return $null }
    $ids = @()
    foreach ($id in $val.Split(',')) { $id = $id.Trim(); if ($id -and $ids -notcontains $id) { $ids += $id } }
    if ($ids.Count -eq 0) { return $null }
    return ($ids -join ',')
}

function Get-EnvChannelSpec {
    $map = Get-SilentDotEnvMap -Path $script:EnvPath
    foreach ($key in @('AGENT_SLACK_ALLOWED_CHANNEL', 'HERMES_SLACK_ALLOWED_CHANNEL')) {
        if ($map.ContainsKey($key)) {
            $val = $map[$key]
            if (-not [string]::IsNullOrWhiteSpace($val)) { return $val.Trim() }
        }
    }
    return $null
}

function Get-BotMemberChannelId {
    param([string]$Token)
    $ids = @()
    $cursor = $null
    do {
        $path = 'conversations.list?types=public_channel,private_channel&exclude_archived=true&limit=200'
        if ($cursor) { $path += "&cursor=$([Uri]::EscapeDataString($cursor))" }
        $resp = Invoke-SlackApiGet -Path $path -Token $Token
        foreach ($ch in @($resp.channels)) {
            if ($ch.is_member -eq $true -and $ch.id -and $ids -notcontains $ch.id) {
                $ids += $ch.id
            }
        }
        $cursor = if ($resp.response_metadata -and $resp.response_metadata.next_cursor) { $resp.response_metadata.next_cursor.Trim() } else { $null }
    } while ($cursor)
    return $ids
}

function Invoke-SlackApiGet {
    param([string]$Path, [string]$Token)
    $url = "$script:SlackApiBase/$Path"
    $headers = @{ Authorization = "Bearer $Token" }
    try { $resp = Invoke-RestMethod -Method Get -Uri $url -Headers $headers -ErrorAction Stop -TimeoutSec 30 }
    catch { throw "Get-SlackAllowedUsers: Slack API call failed ($Path): $($_.Exception.Message)" }
    if (-not $resp.ok) { throw "Get-SlackAllowedUsers: Slack API returned error ($Path): $($resp.error)" }
    return $resp
}

function Test-AllowedByARule {
    param([pscustomobject]$User, [string]$SelfId)
    if ($User.deleted -eq $true) { return $false }
    if ($User.id -eq 'USLACKBOT') { return $false }
    if ($User.id -eq $SelfId) { return $false }
    if ($User.is_bot -eq $true) { return $true }
    if ($User.is_owner -eq $true) { return $true }
    if ($User.is_admin -eq $true) { return $true }
    return $false
}

function Get-SelfId {
    param([string]$Token)
    $resp = Invoke-SlackApiGet -Path 'auth.test' -Token $token
    return $resp.user_id
}

# ---- main ----
$envOverride = Get-EnvAllowedUser
if ($envOverride) {
    Write-LogConsole 'slack-allowed-users' ("allowed users loaded (source=override, users=" + ($envOverride.Split(',').Count) + ")")
    $envOverride
    exit 0
}

$channelSpec = $ChannelId
if (-not $channelSpec) { $channelSpec = Get-EnvChannelSpec }
if (-not $channelSpec) {
    throw "Get-SlackAllowedUsers: AGENT_SLACK_ALLOWED_CHANNEL is not set or empty (fail closed). Set AGENT_SLACK_ALLOWED_CHANNEL (channel ID(s) or 'auto') in root .env, pass -ChannelId, or rerun setup, then restart."
}

$token = Get-HermesBotToken
$selfId = Get-SelfId -Token $token

$targetChannels = @()
$channelSource = 'explicit'
if ($channelSpec -ieq 'auto') {
    $channelSource = 'auto'
    Write-LogConsole 'slack-allowed-users' 'auto-discovering bot member channels via Slack API'
    $targetChannels = @(Get-BotMemberChannelId -Token $token)
    if ($targetChannels.Count -eq 0) { throw "Get-SlackAllowedUsers: AGENT_SLACK_ALLOWED_CHANNEL=auto found 0 member channels (fail closed)" }
} else {
    foreach ($c in $channelSpec.Split(',')) {
        $c = $c.Trim()
        if ($c -and $targetChannels -notcontains $c) { $targetChannels += $c }
    }
    if ($targetChannels.Count -eq 0) {
        throw "Get-SlackAllowedUsers: AGENT_SLACK_ALLOWED_CHANNEL is empty after parsing '$channelSpec' (fail closed). Set AGENT_SLACK_ALLOWED_CHANNEL (channel ID(s) or 'auto') in root .env, pass -ChannelId, or rerun setup, then restart."
    }
}

Write-LogConsole 'slack-allowed-users' ("looking up channel members via Slack API (source=" + $channelSource + ", channels=" + ($targetChannels -join ',') + ")")
$memberIds = @()
foreach ($chId in $targetChannels) {
    $membersResp = Invoke-SlackApiGet -Path ("conversations.members?channel=" + $chId) -Token $token
    foreach ($id in @($membersResp.members)) {
        if ($id -and $memberIds -notcontains $id) { $memberIds += $id }
    }
}

$allowed = @()
foreach ($id in $memberIds) {
    $userResp = Invoke-SlackApiGet -Path ("users.info?user=" + $id) -Token $token
    $user = $userResp.user
    if (Test-AllowedByARule -User $user -SelfId $selfId) { $allowed += $id }
}

if ($allowed.Count -eq 0) { throw "Get-SlackAllowedUsers: no allowed users found for channel(s) $($targetChannels -join ',') (A-rule: bots + owner/admin only)" }

$result = ($allowed -join ',')
Write-LogConsole 'slack-allowed-users' ("" + $allowed.Count + " allowed user(s)")
$result
