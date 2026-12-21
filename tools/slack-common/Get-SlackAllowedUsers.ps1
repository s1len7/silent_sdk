# Returns Slack user IDs allowed to call the agent gateway.
# .env HERMES_SLACK_ALLOWED_USERS overrides dynamic lookup.
# If empty, channel members are fetched via Slack API and filtered by A-rule:
# bots and workspace owner/admin only. API failure throws (fail closed).
# Stdout: comma-separated user IDs only. Logs: Write-Host only (no stdout pollution).
# Required scopes: channels:read, groups:read, users:read
# Channel spec: passed via -ChannelId or .env AGENT_SLACK_ALLOWED_CHANNEL
# (legacy fallback: HERMES_SLACK_ALLOWED_CHANNEL). Use 'auto' to scan all
# non-archived channels the bot is a member of, or comma-separated channel IDs.

[CmdletBinding()]
param([string]$ChannelId, [string]$EnvPath = (Join-Path (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path '.env'))
$ErrorActionPreference = 'Stop'
$script:EnvPath = $EnvPath
$script:SlackApiBase = 'https://slack.com/api'

function Get-DotEnvMap {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { throw "Get-SlackAllowedUsers: .env not found: $Path" }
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
            $first = $val[0]; $last = $val[$val.Length - 1]
            if (($first -eq '"' -and $last -eq '"') -or ($first -eq "'" -and $last -eq "'")) { $val = $val.Substring(1, $val.Length - 2) }
        }
        $map[$key] = $val
    }
    return $map
}

function Get-HermesBotToken {
    $map = Get-DotEnvMap -Path $script:EnvPath
    if (-not $map.ContainsKey('HERMES_SLACK_BOT_TOKEN')) { throw "Get-SlackAllowedUsers: HERMES_SLACK_BOT_TOKEN not found in .env" }
    return $map['HERMES_SLACK_BOT_TOKEN']
}

function Get-EnvAllowedUser {
    $map = Get-DotEnvMap -Path $script:EnvPath
    if (-not $map.ContainsKey('HERMES_SLACK_ALLOWED_USERS')) { return $null }
    $val = $map['HERMES_SLACK_ALLOWED_USERS']
    if ([string]::IsNullOrWhiteSpace($val)) { return $null }
    $ids = @()
    foreach ($id in $val.Split(',')) { $id = $id.Trim(); if ($id -and $ids -notcontains $id) { $ids += $id } }
    if ($ids.Count -eq 0) { return $null }
    return ($ids -join ',')
}

function Get-EnvChannelSpec {
    $map = Get-DotEnvMap -Path $script:EnvPath
    foreach ($key in @('AGENT_SLACK_ALLOWED_CHANNEL', 'HERMES_SLACK_ALLOWED_CHANNEL')) {
        if ($map.ContainsKey($key)) {
            $val = $map[$key]
            if (-not [string]::IsNullOrWhiteSpace($val)) { return $val.Trim() }
        }
    }
    return $null
}

function Get-BotMemberChannelIds {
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
    try { $resp = Invoke-RestMethod -Method Get -Uri $url -Headers $headers -ErrorAction Stop }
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
    Write-Host ("Get-SlackAllowedUsers: using .env override (" + ($envOverride.Split(',').Count) + " users)")
    $envOverride
    exit 0
}

$channelSpec = $ChannelId
if (-not $channelSpec) { $channelSpec = Get-EnvChannelSpec }
if (-not $channelSpec) { throw "Get-SlackAllowedUsers: no channel spec configured (set .env AGENT_SLACK_ALLOWED_CHANNEL or pass -ChannelId)" }

$token = Get-HermesBotToken
$selfId = Get-SelfId -Token $token

$targetChannels = @()
if ($channelSpec -ieq 'auto') {
    Write-Host "Get-SlackAllowedUsers: auto-discovering bot member channels via Slack API"
    $targetChannels = @(Get-BotMemberChannelIds -Token $token)
    if ($targetChannels.Count -eq 0) { throw "Get-SlackAllowedUsers: bot is not a member of any active channel (auto)" }
} else {
    foreach ($c in $channelSpec.Split(',')) {
        $c = $c.Trim()
        if ($c -and $targetChannels -notcontains $c) { $targetChannels += $c }
    }
    if ($targetChannels.Count -eq 0) { throw "Get-SlackAllowedUsers: empty channel spec '$channelSpec'" }
}

Write-Host ("Get-SlackAllowedUsers: looking up channel members via Slack API (channels=" + ($targetChannels -join ',') + ")")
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
Write-Host ("Get-SlackAllowedUsers: " + $allowed.Count + " allowed user(s)")
$result
